"""Turns what the user typed or said into a saved task."""

from earshot import Utterance
from pydantic import BaseModel, ValidationError
from switchboard import ActionResult, Switchboard, planner

from dayloom.gemini import Gemini
from dayloom.models import NewTask, Task
from dayloom.store import Store
from dayloom.timezone import LOCAL

SURE = 0.9  # below this, switchboard had to guess something

board = Switchboard()
planner.register(board)


class CommandProblem(Exception):
    """The command can't be carried out. The message is shown to the user."""


class CommandResult(BaseModel):
    task: Task
    sure: bool


def understand(utterance: Utterance, gemini: Gemini | None) -> ActionResult | None:
    """Our own rules first. Gemini is only asked when they aren't sure."""
    now = utterance.timestamp.astimezone(LOCAL)
    result = board.handle(utterance.text, now)
    if gemini and utterance.text.strip() and (result is None or result.confidence < SURE):
        result = gemini.understand(utterance.text, now) or result
    return result


def run_command(utterance: Utterance, store: Store, gemini: Gemini | None = None) -> CommandResult:
    result = understand(utterance, gemini)
    if result is None:
        raise CommandProblem("I couldn't find a task in that. What do you need to do?")
    if result.reminder_offsets_min and not result.has_time:
        raise CommandProblem("What time is it due? Add a time so I know when to remind you.")
    try:
        new = NewTask.model_validate(result.model_dump())
    except ValidationError:  # e.g. a reminder ten years before
        raise CommandProblem("I can't save that. Try wording it differently.") from None
    return CommandResult(
        task=store.add_task(new, utterance.timestamp), sure=result.confidence >= SURE
    )
