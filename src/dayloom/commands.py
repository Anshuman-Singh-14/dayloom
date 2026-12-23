"""Turns what the user typed (or, one day, said) into a saved task."""

from earshot import Utterance
from pydantic import BaseModel, ValidationError
from switchboard import Switchboard, planner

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


def run_command(utterance: Utterance, store: Store) -> CommandResult:
    result = board.handle(utterance.text, utterance.timestamp.astimezone(LOCAL))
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
