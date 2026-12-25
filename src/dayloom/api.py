import mimetypes
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, date, datetime
from pathlib import Path
from uuid import UUID

from earshot import Utterance
from fastapi import FastAPI, HTTPException, Request, Response
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import AwareDatetime, BaseModel, PositiveInt, SecretStr

from dayloom import popups
from dayloom.backup import BackupProblem, Backups, BackupStatus
from dayloom.commands import CommandProblem, CommandResult, run_command
from dayloom.ears import Ears, EarsStatus
from dayloom.gemini import Gemini, GeminiProblem, GeminiStatus
from dayloom.history import HistoryPage
from dayloom.models import NewTask, ScheduledTime, Suggestion, Task, TaskChange
from dayloom.popups import Popup, Popups
from dayloom.reminders import ReminderChecker
from dayloom.settings import Settings, SettingsFile
from dayloom.sound import Devices, Sound, SoundProblem
from dayloom.store import ReminderTooEarly, Store, TaskNotFound, TimeTaken
from dayloom.telegram import Telegram, TelegramProblem, TelegramStatus
from dayloom.voice import Heard, Voice, VoiceProblem, VoiceStatus
from dayloom.wake_name import NameProblem

HOST = "127.0.0.1"
PORT = 8765
WEB_FOLDER = Path(__file__).parent / "web"  # made by "npm run build"

# Some Windows programs register .js as plain text, and browsers refuse to run that.
mimetypes.add_type("text/javascript", ".js")


TOO_EARLY = "It repeats too often for a reminder that early. Pick a later reminder."


class Command(BaseModel):
    text: str


class ChosenBackup(BaseModel):
    name: str


class WakeWordName(BaseModel):
    name: str


class Recognised(BaseModel):
    recognised: int  # how many of the user's recordings


class SecretKey(BaseModel):
    key: SecretStr  # shown as ***** if it is ever printed


class Answer(BaseModel):
    value: str | None = None  # the button that was clicked, or null for just closing it


def create_app(
    store: Store,
    checker: ReminderChecker,
    settings: SettingsFile,
    voice: Voice,
    gemini: Gemini,
    sound: Sound,
    reminders: Popups,
    backups: Backups,
    telegram: Telegram,
    ears: Ears,
    web_folder: Path = WEB_FOLDER,
) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        checker.start()
        backups.start()
        telegram.start()
        ears.start()
        yield
        ears.stop()
        telegram.stop()
        backups.stop()
        checker.stop()

    app = FastAPI(title="Dayloom", lifespan=lifespan)

    @app.middleware("http")
    async def only_our_own_pages(
        request: Request, call_next: Callable[[Request], Awaitable[Response]]
    ) -> Response:
        """Stop websites open in the user's browser from using this API."""
        us = f"{HOST}:{PORT}"
        # Browsers add Origin themselves; a page can't fake it. The Host check stops a
        # site that points its own domain name at 127.0.0.1.
        origin = request.headers.get("origin")
        if request.headers.get("host") != us or origin not in (None, f"http://{us}"):
            return JSONResponse({"detail": "Only Dayloom may use this API"}, status_code=403)
        return await call_next(request)

    # Plain "def" endpoints run in a worker thread, so slow disk access blocks nobody.
    @app.get("/api/tasks")
    def list_tasks() -> list[Task]:
        return store.list_tasks()

    @app.post("/api/tasks", status_code=201)
    def add_task(new: NewTask) -> Task:
        return store.add_task(new, datetime.now(UTC))

    @app.put("/api/tasks/{task_id}")
    def edit_task(task_id: UUID, new: NewTask) -> Task:
        return store.edit_task(task_id, new, datetime.now(UTC))

    @app.patch("/api/tasks/{task_id}", status_code=204)
    def change_task(task_id: UUID, change: TaskChange) -> None:
        store.change_task(task_id, change, datetime.now(UTC))

    @app.get("/api/tasks/{task_id}/suggestion")
    def suggest_time(task_id: UUID, after: AwareDatetime | None = None) -> Suggestion:
        return store.suggest_time(task_id, settings.current, datetime.now(UTC), after)

    @app.post("/api/tasks/{task_id}/schedule")
    def schedule_task(task_id: UUID, chosen: ScheduledTime) -> Task:
        return store.schedule_task(task_id, chosen.start, settings.current, datetime.now(UTC))

    @app.exception_handler(TimeTaken)
    def time_taken(request: Request, problem: TimeTaken) -> JSONResponse:
        detail = "That time isn't free any more. Try another one."
        return JSONResponse({"detail": detail}, status_code=409)

    @app.exception_handler(TaskNotFound)
    def task_not_found(request: Request, problem: TaskNotFound) -> JSONResponse:
        return JSONResponse({"detail": "That task no longer exists."}, status_code=404)

    @app.exception_handler(ReminderTooEarly)
    def reminder_too_early(request: Request, problem: ReminderTooEarly) -> JSONResponse:
        return JSONResponse({"detail": TOO_EARLY}, status_code=422)

    @app.post("/api/commands", status_code=201)
    def command(new: Command) -> CommandResult:
        utterance = Utterance(text=new.text, source="typed", timestamp=datetime.now(UTC))
        try:
            return run_command(utterance, store, settings.current, gemini)
        except CommandProblem as problem:
            raise HTTPException(422, str(problem)) from None

    @app.get("/api/history")
    def read_history(
        search: str = "", day: date | None = None, limit: PositiveInt = 100
    ) -> HistoryPage:
        return store.read_history(settings.current.priorities, search.strip(), day, limit)

    @app.get("/api/backups")
    def backup_status() -> BackupStatus:
        return backups.status()

    @app.post("/api/backups", status_code=201)
    def back_up() -> BackupStatus:
        backups.make(datetime.now(UTC))
        return backups.status()

    @app.post("/api/backups/restore", status_code=204)
    def restore(chosen: ChosenBackup) -> None:
        backups.restore(chosen.name, datetime.now(UTC))

    @app.post("/api/backups/open", status_code=204)
    def open_backups() -> None:
        backups.open_folder()

    @app.exception_handler(BackupProblem)
    def backup_problem(request: Request, problem: BackupProblem) -> JSONResponse:
        return JSONResponse({"detail": str(problem)}, status_code=422)

    @app.get("/api/settings")
    def get_settings() -> Settings:
        return settings.current

    @app.put("/api/settings")
    def save_settings(new: Settings) -> Settings:
        return settings.save(new)

    @app.get("/api/sound-devices")
    def sound_devices() -> Devices:
        return sound.devices()

    @app.get("/api/alarms")
    def list_alarms() -> list[str]:
        return sound.alarms()

    @app.post("/api/alarms", status_code=201)
    async def add_alarm(name: str, request: Request) -> str:
        return await run_in_threadpool(sound.add_alarm, name, await request.body())

    @app.exception_handler(SoundProblem)
    def sound_problem(request: Request, problem: SoundProblem) -> JSONResponse:
        return JSONResponse({"detail": str(problem)}, status_code=422)

    @app.get("/api/popups")
    def list_popups() -> list[Popup]:
        return reminders.showing()

    @app.post("/api/popups/test", status_code=204)
    def test_popup(priority: str | None = None) -> None:
        popups.show_test(priority)

    @app.post("/api/popups/{popup_id}", status_code=204)
    def answer_popup(popup_id: UUID, answer: Answer) -> None:
        reminders.answer(popup_id, answer.value)

    # The key can be set and removed, but never read back.
    @app.get("/api/gemini")
    def gemini_status() -> GeminiStatus:
        return gemini.status()

    @app.put("/api/gemini")
    def connect_gemini(new: SecretKey) -> GeminiStatus:
        gemini.connect(new.key.get_secret_value())
        return gemini.status()

    @app.delete("/api/gemini")
    def disconnect_gemini() -> GeminiStatus:
        gemini.disconnect()
        return gemini.status()

    @app.exception_handler(GeminiProblem)
    def gemini_problem(request: Request, problem: GeminiProblem) -> JSONResponse:
        return JSONResponse({"detail": str(problem)}, status_code=422)

    @app.get("/api/telegram")
    def telegram_status() -> TelegramStatus:
        return telegram.status()

    @app.put("/api/telegram")
    def connect_telegram(new: SecretKey) -> TelegramStatus:
        telegram.connect(new.key.get_secret_value())
        return telegram.status()

    @app.delete("/api/telegram")
    def disconnect_telegram() -> TelegramStatus:
        telegram.disconnect()
        return telegram.status()

    @app.exception_handler(TelegramProblem)
    def telegram_problem(request: Request, problem: TelegramProblem) -> JSONResponse:
        return JSONResponse({"detail": str(problem)}, status_code=422)

    @app.get("/api/ears")
    def ears_status() -> EarsStatus:
        return ears.status()

    @app.put("/api/ears/name")
    def change_wake_name(new: WakeWordName) -> EarsStatus:
        ears.change_name(new.name)
        return ears.status()

    @app.post("/api/ears/recordings", status_code=201)
    def record_wake_name() -> EarsStatus:
        ears.record_name()
        return ears.status()

    @app.delete("/api/ears/recordings")
    def forget_recordings() -> EarsStatus:
        ears.forget_recordings()
        return ears.status()

    @app.post("/api/ears/learn")
    def learn_voice(new: WakeWordName) -> Recognised:
        return Recognised(recognised=ears.learn_voice(new.name))

    @app.exception_handler(NameProblem)
    def name_problem(request: Request, problem: NameProblem) -> JSONResponse:
        return JSONResponse({"detail": str(problem)}, status_code=422)

    @app.get("/api/voice")
    def voice_status() -> VoiceStatus:
        return voice.status()

    @app.post("/api/voice/download", status_code=202)
    def download_voice() -> VoiceStatus:
        voice.start_download()
        return voice.status()

    @app.post("/api/voice/start", status_code=204)
    def start_listening() -> None:
        voice.start()

    @app.post("/api/voice/stop")
    def stop_listening() -> Heard:
        return voice.stop()

    @app.exception_handler(VoiceProblem)
    def voice_problem(request: Request, problem: VoiceProblem) -> JSONResponse:
        return JSONResponse({"detail": str(problem)}, status_code=409)

    # Last, because "/" matches every address the endpoints above did not.
    # check_dir=False lets the backend run, and be tested, before the page is built.
    app.mount("/", StaticFiles(directory=web_folder, html=True, check_dir=False))
    return app
