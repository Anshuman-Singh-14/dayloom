"""Keeps the user's tasks the same here and in the chat with their own Telegram bot.

Dayloom asks Telegram for new messages, so nothing on the internet needs to reach this PC.
Anyone can write to a bot, so only the chat that has sent our secret code is listened to.
"""

import io
import json
import logging
import re
import secrets
from collections.abc import Callable
from datetime import UTC, datetime
from http.client import HTTPException
from threading import Event, Lock, RLock, Thread
from urllib.error import HTTPError
from urllib.request import Request, urlopen

import numpy as np
import soundfile
from earshot import Utterance
from earshot.microphone import LONGEST_SECONDS, RATE
from pingpost import Button
from pydantic import BaseModel, ValidationError

from dayloom.commands import CommandProblem, describe, run_command
from dayloom.gemini import Gemini
from dayloom.models import DueReminder
from dayloom.phone_view import Alert, alert_state, task_list
from dayloom.popups import SNOOZE_MIN, handle_click, reminder_buttons, reminder_message
from dayloom.secret_file import SecretFile
from dayloom.settings import SettingsFile
from dayloom.store import Store
from dayloom.voice import Voice, VoiceProblem

log = logging.getLogger(__name__)

SERVICE = "https://api.telegram.org"
LISTEN_SECONDS = 25  # Telegram answers sooner if there is a message
WAIT_SECONDS = 10
SYNC_SECONDS = 2  # between looks at what has changed
SYNC_RETRY_SECONDS = 30
LONGEST_MESSAGE = 4096  # Telegram refuses longer ones
MOST_ALERTS = 20  # older ones stay as they are
RETRY_SECONDS = (5, 30, 120, 300)  # for a reminder, when the internet is down

HELP = (
    "Send me a task as a message or a voice note, like:\n"
    "dbms lab tomorrow 4 pm, remind me 30 min before"
)
NO_KEY = "Telegram didn't accept that key. Copy all of it again from BotFather."
OFFLINE = "I couldn't reach Telegram. Check your internet connection."
KEY_REMOVED = "Telegram no longer accepts this key. Remove it, then connect again."
BUSY = "Another program is using this bot. Close it, or make a new bot for Dayloom."


class TelegramProblem(Exception):
    """Telegram can't be connected. The message is shown to the user."""


class TelegramStatus(BaseModel):
    bot: str | None = None  # its name, once there is a key
    code: str | None = None  # what the user must still send to the bot
    problem: str | None = None


class Link(BaseModel):
    """Everything about the connection. Kept in an encrypted file."""

    token: str
    bot: str
    code: str
    chat: int | None = None  # the user's chat, once it has sent the code
    list_id: int | None = None  # the pinned message with the tasks
    alerts: list[Alert] = []


class Telegram:
    def __init__(
        self,
        key_file: SecretFile,
        store: Store,
        settings: SettingsFile,
        voice: Voice,
        gemini: Gemini,
        on_answer: Callable[[str], None],
        service: str = SERVICE,
    ) -> None:
        self._key_file = key_file
        self._store, self._settings, self._voice, self._gemini = store, settings, voice, gemini
        self._on_answer = on_answer  # gets the value of a button pressed in the chat
        self._service = service
        self._lock = RLock()  # for changes to the link
        self._file_lock = Lock()  # so a removed key can't be written back
        self._stop = Event()
        self._problem: str | None = None
        self._link: Link | None = None
        try:
            self._link = Link.model_validate_json(key_file.read() or "")
        except ValidationError:
            pass  # not connected

    def start(self) -> None:
        if self._link:
            for work in (self._listen, self._sync):
                Thread(target=work, args=[self._link], name="telegram", daemon=True).start()

    def stop(self) -> None:
        self._stop.set()  # not waited for, because it may be in the middle of a long question

    def status(self) -> TelegramStatus:
        link = self._link
        if link is None:
            return TelegramStatus()
        code = link.code if link.chat is None else None
        return TelegramStatus(bot=link.bot, code=code, problem=self._problem)

    def connect(self, key: str) -> None:
        """Keep the key, if Telegram accepts it."""
        key = key.strip()
        if not re.fullmatch(r"\d+:[A-Za-z0-9_-]+", key):
            raise TelegramProblem(NO_KEY)
        try:
            bot = self._call(key, "getMe")["username"]
        except HTTPError as problem:
            refused = problem.code in (401, 404)
            raise TelegramProblem(NO_KEY if refused else OFFLINE) from None
        except (OSError, HTTPException, ValueError):
            raise TelegramProblem(OFFLINE) from None
        self._problem = None
        self._link = Link(token=key, bot=bot, code=secrets.token_hex(4))
        self._key_file.save(self._link.model_dump_json())
        self.start()

    def disconnect(self) -> None:
        with self._file_lock:
            self._link = None  # this also ends the thread that listens
            self._key_file.delete()

    def remind(self, reminder: DueReminder) -> None:
        """Send a reminder in the background, so a slow connection doesn't hold up the popup."""
        link = self._link
        if link and link.chat and self._settings.current.telegram_reminders:
            Thread(target=self._remind, args=(link, reminder), daemon=True).start()

    def _remind(self, link: Link, reminder: DueReminder) -> None:
        message = reminder_message(reminder)
        buttons = reminder_buttons(reminder.id, reminder.task_id)
        for wait in (*RETRY_SECONDS, None):
            try:
                text = f"⏰ {message.title}\n{message.body}"
                sent = self._send(link, text, buttons)
                alert = Alert(
                    message_id=sent["message_id"],
                    text=text,
                    reminder_id=reminder.id,
                    task_id=reminder.task_id,
                    title=reminder.title,
                )
                with self._lock:
                    # A snoozed reminder comes again. Its first message is finished.
                    others = [a for a in link.alerts if a.reminder_id != reminder.id]
                    link.alerts = [*others, alert][-MOST_ALERTS:]
                    self._save(link)
                return
            except (OSError, HTTPException, ValueError) as problem:
                log.warning("Couldn't send a reminder to Telegram: %s", type(problem).__name__)
            if wait is None or self._stop.wait(wait) or self._link is not link:
                return

    def _save(self, link: Link) -> None:
        with self._file_lock:
            if self._link is link:  # not disconnected meanwhile
                self._key_file.save(link.model_dump_json())

    def _sync(self, link: Link) -> None:
        """Make the chat match the tasks, whatever changed them, until it is disconnected."""
        shown = None  # the list as it is in the chat
        while self._link is link and not self._stop.is_set():
            wait = SYNC_SECONDS
            if link.chat:
                try:
                    wanted = task_list(self._store.list_tasks(), datetime.now(UTC))
                    if wanted != shown:
                        self._show_list(link, wanted)
                        shown = wanted
                    self._update_alerts(link)
                except Exception as problem:  # usually no internet
                    log.warning("Couldn't update the Telegram chat: %s", type(problem).__name__)
                    wait = SYNC_RETRY_SECONDS
            self._stop.wait(wait)

    def _show_list(self, link: Link, text: str) -> None:
        """Change the pinned message. If there is none, or the user deleted it, make a new one."""
        if link.list_id and self._edit(link, link.list_id, text):
            return
        message = {"chat_id": link.chat, "text": text, "disable_notification": True}
        message["link_preview_options"] = {"is_disabled": True}
        sent = self._call(link.token, "sendMessage", message)
        with self._lock:
            link.list_id = sent["message_id"]
            self._save(link)
        pin = {"chat_id": link.chat, "message_id": link.list_id, "disable_notification": True}
        self._call(link.token, "pinChatMessage", pin)

    def _update_alerts(self, link: Link) -> None:
        with self._lock:  # one at a time, so an older look at the tasks can't win
            tasks = self._store.list_tasks()
            for alert in link.alerts:
                state = alert_state(alert, tasks)
                if state == alert.state:
                    continue
                text = f"{alert.text}\n\n{state}" if state else alert.text
                buttons = [] if state else reminder_buttons(alert.reminder_id, alert.task_id)
                self._edit(link, alert.message_id, text, buttons)
                alert.state = state
                self._save(link)

    def _edit(self, link: Link, message_id: int, text: str, buttons: list[Button] = []) -> bool:
        """False if the message is gone."""
        message = {
            "chat_id": link.chat,
            "message_id": message_id,
            "text": text[:LONGEST_MESSAGE],
            "link_preview_options": {"is_disabled": True},
            "reply_markup": keyboard(buttons),  # without buttons, the old ones go away
        }
        try:
            self._call(link.token, "editMessageText", message)
        except HTTPError as problem:
            if problem.code != 400:
                raise
            return b"not modified" in problem.read()  # it already says that
        return True

    def _listen(self, link: Link) -> None:
        """Ask for new messages until the bot is disconnected."""
        following = 0  # asking for this number tells Telegram we have the ones before it
        while self._link is link and not self._stop.is_set():
            question = {
                "offset": following,
                "timeout": LISTEN_SECONDS,
                "allowed_updates": ["message", "callback_query"],
            }
            try:
                updates = self._call(link.token, "getUpdates", question, LISTEN_SECONDS)
            except (OSError, HTTPException, ValueError) as problem:
                code = getattr(problem, "code", None)
                self._problem = {401: KEY_REMOVED, 404: KEY_REMOVED, 409: BUSY}.get(code, OFFLINE)
                self._stop.wait(5)
                continue
            self._problem = None
            for update in updates:
                if self._link is not link:
                    return
                following = update["update_id"] + 1
                try:
                    self._handle(link, update)
                except Exception:  # one bad message must not stop the rest
                    log.exception("Couldn't handle a Telegram message")

    def _handle(self, link: Link, update: dict) -> None:
        if click := update.get("callback_query"):
            if click["from"]["id"] == link.chat:
                self._click(link, click)
            return
        message = update.get("message")
        if not message or message["chat"]["type"] != "private":
            return
        chat, text = message["chat"]["id"], message.get("text", "").strip()
        if link.chat is None:
            if text.removeprefix("/start").strip().lower() == link.code:
                link.chat = chat
                with self._lock:
                    self._save(link)
                self._send(link, f"Connected to Dayloom.\n\n{HELP}")
            return
        if chat != link.chat:
            return  # a stranger
        # "In 30 minutes" counts from when it was sent, even if this PC was off then.
        sent_at = datetime.fromtimestamp(message["date"], UTC)
        try:
            if "voice" in message:
                text = self._hear(link, message["voice"])
                heard = f"I heard: “{text}”\n\n"
            elif text and not text.startswith("/"):
                heard = ""
            else:
                self._send(link, HELP)
                return
        except VoiceProblem as problem:
            self._send(link, str(problem))
            return
        utterance = Utterance(text=text, source="telegram", timestamp=sent_at)
        try:
            result = run_command(utterance, self._store, self._settings.current, self._gemini)
        except CommandProblem as problem:
            self._send(link, f"{heard}{problem}")
            return
        undo = [Button(label="Undo", value=f"undo:{result.task.id}")]
        self._send(link, heard + "\n".join(describe(result)), undo)

    def _hear(self, link: Link, voice: dict) -> str:
        """Turn a voice note into text, on this PC."""
        if voice["duration"] > LONGEST_SECONDS:
            raise VoiceProblem(f"That's too long for me. Keep it under {LONGEST_SECONDS} seconds.")
        if not self._voice.status().ready:
            raise VoiceProblem(
                "Voice notes need Dayloom's speech model. In Dayloom on your PC, click the"
                " microphone to download it, then send this again."
            )
        path = self._call(link.token, "getFile", {"file_id": voice["file_id"]})["file_path"]
        address = f"{self._service}/file/bot{link.token}/{path}"
        with urlopen(address, timeout=WAIT_SECONDS) as response:
            sound = read_sound(response.read())
        text = self._voice.transcribe(sound)
        if not text:
            raise VoiceProblem("I couldn't hear any words in that. Try again?")
        return text

    def _click(self, link: Link, click: dict) -> None:
        worked = handle_click(click["data"], self._store, datetime.now(UTC))
        self._on_answer(click["data"])
        action = click["data"].partition(":")[0]
        said = {"undo": "Removed", "done": "✓ Done", "snooze": f"Snoozed for {SNOOZE_MIN} min"}
        answer = said[action] if worked else "This task has changed since. Check it in Dayloom."
        # Buttons keep spinning on the phone until this answer.
        self._call(link.token, "answerCallbackQuery", {"callback_query_id": click["id"]})
        message = click["message"]
        if message["message_id"] in [alert.message_id for alert in link.alerts]:
            self._update_alerts(link)
        else:
            self._edit(link, message["message_id"], f"{message.get('text', '')}\n\n{answer}")

    def _send(self, link: Link, text: str, buttons: list[Button] = []) -> dict:
        message = {"chat_id": link.chat, "text": text[:LONGEST_MESSAGE]}
        message["reply_markup"] = keyboard(buttons)
        return self._call(link.token, "sendMessage", message)

    def _call(self, token: str, method: str, body: dict | None = None, listen: int = 0):
        # Telegram wants the key in the address, so never log the address.
        request = Request(
            f"{self._service}/bot{token}/{method}",
            json.dumps(body or {}).encode(),
            {"Content-Type": "application/json"},
        )
        with urlopen(request, timeout=listen + WAIT_SECONDS) as response:
            return json.load(response)["result"]


def keyboard(buttons: list[Button]) -> dict:
    row = [{"text": button.label, "callback_data": button.value} for button in buttons]
    return {"inline_keyboard": [row] if row else []}


def read_sound(data: bytes) -> np.ndarray:
    """Open a voice note, at the speed the speech model expects."""
    try:
        sound, rate = soundfile.read(io.BytesIO(data), dtype="float32", always_2d=True)
    except soundfile.SoundFileError:
        raise VoiceProblem("I couldn't open that voice note. Try again?") from None
    sound = sound.mean(axis=1)  # one channel
    if rate == RATE or not len(sound):
        return sound
    # Split it into pitches, leave out the ones that don't fit in the new speed, and join it.
    length = len(sound) * RATE // rate
    pitches = np.fft.rfft(sound)[: length // 2 + 1]
    return (np.fft.irfft(pitches, length) * (length / len(sound))).astype("float32")
