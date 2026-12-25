"""Understands "Nozick, edit at 6 pm": what should change about a task, and what stays the same."""

import re
from difflib import SequenceMatcher
from uuid import UUID

from earshot import Utterance
from switchboard import ActionResult
from switchboard.planner.dates import take_day
from switchboard.planner.durations import FROM_NOW

from dayloom.commands import SURE, CommandProblem, CommandResult, take_priority, understand
from dayloom.gemini import Gemini
from dayloom.habits import start_of_day, usual_reminder
from dayloom.models import NewTask, Task
from dayloom.settings import Settings
from dayloom.store import ReminderTooEarly, Store, TaskNotFound
from dayloom.timezone import LOCAL

# The speech model sometimes writes "at it" or "Edith".
EDIT = re.compile(r"\b(?:edit(?:s|ed|h)?|audit|(?:at|add) it)\b[^\w]*", re.IGNORECASE)
ALIKE = 0.45  # how much of the name must be right. "Knows it" is still Nozick
# "make it", "change the time to", "call it". Only what follows matters.
_IT = r"(?:it|this|that|the\s+(?:time|date|day|title|name|task))"
_VERB = r"(?:make|change|move|set|shift|push|call|name|rename)"
LEAD = re.compile(
    r"^\W*(?:(?:actually|please|no(?=[,.]))\b\W*)*"
    rf"(?:{_VERB}\s+(?:{_IT}(?:\s+(?:to|as)\b)?|to\b)|(?:{_IT}\s+)?to\b)?\W*",
    re.IGNORECASE,
)
NOTHING = "I couldn't find a change in that. Try “at 6 pm”, “tomorrow” or “call it os lab”."
TOO_EARLY = "That reminder is too early for a task that repeats."
# Stands in for the title, to see whether the user said a new one.
SAME = "Sametitle"


def after_edit(text: str, name: str) -> str | None:
    """What was said after "Nozick, edit". None if that wasn't said.

    There may be other words before it. The name may be missing, if it was the wake word.
    """
    last = _letters(name.split()[-1])
    for match in EDIT.finditer(text):
        before = text[: match.start()].split()
        said = [_letters("".join(before[-count:])) for count in (1, 2)]
        if not before or max(SequenceMatcher(None, s, last).ratio() for s in said) >= ALIKE:
            return text[match.end() :].strip()
    return None


def _letters(text: str) -> str:
    return "".join(filter(str.isalpha, text.lower()))


def edit(
    task_id: UUID, spoken: Utterance, store: Store, settings: Settings, gemini: Gemini | None
) -> CommandResult:
    """Change only what was mentioned."""
    task = next((task for task in store.list_tasks() if task.id == task_id), None)
    if task is None:
        raise CommandProblem("That task isn't on your list any more.")
    old = NewTask(
        **task.model_dump(include=set(NewTask.model_fields)),
        reminder_offsets_min=[reminder.offset_min for reminder in task.reminders],
    )
    new, sure = _changed(old, spoken, settings, gemini)
    if new == old:
        raise CommandProblem(NOTHING)
    try:
        return CommandResult(task=store.edit_task(task_id, new, spoken.timestamp), sure=sure)
    except ReminderTooEarly:
        raise CommandProblem(TOO_EARLY) from None
    except TaskNotFound:  # deleted just now
        raise CommandProblem("That task isn't on your list any more.") from None


def _changed(
    old: NewTask, spoken: Utterance, settings: Settings, gemini: Gemini | None
) -> tuple[NewTask, bool]:
    now, text = spoken.timestamp, LEAD.sub("", spoken.text)
    new = old.model_copy()
    if settings.priorities_on:
        priority, text = take_priority(text, settings.priorities)
        new.priority = priority or old.priority
    if not re.search(r"\w", text):
        return new, True
    if re.fullmatch(rf"{FROM_NOW}\W*", text, re.IGNORECASE):  # just "10 minutes"
        text = f"in {text}"

    due = old.due_at and old.due_at.astimezone(LOCAL)
    said_day = take_day(text, now.date())[0] or re.search(
        rf"\b(?:in|after)\s+{FROM_NOW}", text, re.IGNORECASE
    )
    if due and not said_day:
        now = max(now, start_of_day(due.date()))  # "at 6 pm" is on the task's own day

    def details(text: str) -> ActionResult:
        return understand(Utterance(text=f"{SAME} {text}", source="voice", timestamp=now), None)

    said = details(text)
    if said.title != SAME:  # there is a new title too
        said = understand(Utterance(text=text, source="voice", timestamp=now), gemini)
        if said is None:  # only words like "to the"
            raise CommandProblem(NOTHING)
        new.title = said.title
    if said.due_at:
        new.due_at, new.has_time = said.due_at, said.has_time
        if due and old.has_time and not said.has_time:  # "tomorrow" keeps the time
            new.due_at, new.has_time = details(f"{text} at {due:%H:%M}").due_at, True
        # Moving a habit to another day only moves this one. It comes back on its usual day.
        new.repeat_days = said.repeat_days or old.repeat_days
    new.duration_min = said.duration_min or old.duration_min

    if said.no_reminder:
        new.reminder_offsets_min = []
    elif said.reminder_offsets_min:
        new.reminder_offsets_min = said.reminder_offsets_min
    elif old.reminder_offsets_min == usual_reminder(old, settings, spoken.timestamp) or not due:
        new.reminder_offsets_min = usual_reminder(new, settings, spoken.timestamp)
    if new.reminder_offsets_min and not new.has_time:
        raise CommandProblem("What time is it due? Add a time so I know when to remind you.")
    return new, said.due_at is None or said.confidence >= SURE
