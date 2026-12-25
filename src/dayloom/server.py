"""Runs the API in the background, because the window needs the main thread."""

import time
from collections.abc import Iterator
from contextlib import contextmanager
from threading import Thread

import uvicorn
from fastapi import FastAPI

from dayloom.api import HOST, PORT


class CannotStart(Exception):
    """The message is shown to the user."""


@contextmanager
def running(app: FastAPI) -> Iterator[str]:
    """Serve the app inside a "with" block. Gives you its address."""
    server = uvicorn.Server(uvicorn.Config(app, host=HOST, port=PORT, log_level="warning"))
    thread = Thread(target=server.run, name="server", daemon=True)
    thread.start()
    while not server.started:
        if not thread.is_alive():
            raise CannotStart(
                f"Dayloom can't start, because another program is using port {PORT}."
                " Close that program, or restart the PC, and try again."
            )
        time.sleep(0.05)
    try:
        yield f"http://{HOST}:{PORT}"
    finally:
        server.should_exit = True
        thread.join(timeout=10)
