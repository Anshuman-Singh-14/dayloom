import mimetypes
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from datetime import UTC, datetime
from pathlib import Path

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles

from dayloom.models import NewTask, Task
from dayloom.reminders import ReminderChecker
from dayloom.store import Store

HOST = "127.0.0.1"
PORT = 8765
WEB_FOLDER = Path(__file__).parent / "web"  # made by "npm run build"

# Some Windows programs register .js as plain text, and browsers refuse to run that.
mimetypes.add_type("text/javascript", ".js")


def create_app(store: Store, checker: ReminderChecker, web_folder: Path = WEB_FOLDER) -> FastAPI:
    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        checker.start()
        yield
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

    # Last, because "/" matches every address the endpoints above did not.
    # check_dir=False lets the backend run, and be tested, before the page is built.
    app.mount("/", StaticFiles(directory=web_folder, html=True, check_dir=False))
    return app
