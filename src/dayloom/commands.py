"""Turns what the user typed or said into a saved task."""

import re

from earshot import Utterance
from pydantic import BaseModel, ValidationError
from switchboard import ActionResult, Switchboard, planner

from dayloom.gemini import Gemini
from dayloom.habits import usual_reminder
from dayloom.models import NewTask, Task
from dayloom.settings import Priority, Settings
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
        better = gemini.understand(utterance.text, now)
        if better and result:
            better.no_reminder = result.no_reminder  # Gemini isn't asked about this
        result = better or result
    return result


def take_priority(text: str, priorities: list[Priority]) -> tuple[str | None, str]:
    """Cut "high priority" or "priority high" out of the text. Returns the priority's id too."""
    for priority in priorities:
        name = re.escape(priority.name)
        phrase = rf"(?<!\w)(?:with\s+)?(?:{name}\s+priority|priority\s*:?\s+{name})(?!\w)"
        rest = re.sub(phrase, " ", text, count=1, flags=re.IGNORECASE)
        if rest != text:
            return priority.id, rest
    return None, text


def run_command(
    utterance: Utterance, store: Store, settings: Settings, gemini: Gemini | None = None
) -> CommandResult:
    priority = None
    if settings.priorities_on:
        priority, text = take_priority(utterance.text, settings.priorities)
        utterance = utterance.model_copy(update={"text": text})
    result = understand(utterance, gemini)
    if result is None:
        raise CommandProblem("I couldn't find a task in that. What do you need to do?")
    if result.reminder_offsets_min and not result.has_time:
        raise CommandProblem("What time is it due? Add a time so I know when to remind you.")
    try:
        new = NewTask.model_validate(result.model_dump() | {"priority": priority})
    except ValidationError:  # e.g. a reminder ten years before
        raise CommandProblem("I can't save that. Try wording it differently.") from None
    if not new.reminder_offsets_min and not result.no_reminder:
        new.reminder_offsets_min = usual_reminder(new, settings, utterance.timestamp)
    return CommandResult(
        task=store.add_task(new, utterance.timestamp), sure=result.confidence >= SURE
    )
