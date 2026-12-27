"""Writes spoken numbers as digits, so "at five p.m." is understood like "at 5 pm"."""

import re

ONES = (
    "zero one two three four five six seven eight nine ten eleven twelve thirteen fourteen"
    " fifteen sixteen seventeen eighteen nineteen"
).split()
TENS = {"twenty": 20, "thirty": 30, "forty": 40, "fifty": 50}
NUMBERS = {word: number for number, word in enumerate(ONES)} | TENS

_word = "|".join(NUMBERS)
_number = rf"(?:(?:{'|'.join(TENS)})[ -](?:{'|'.join(ONES[1:10])})|{_word})"
_half = r"(?:[ap]\.?\s?m\b\.?|o'?clock)"
# Only where a number is a time. "Read chapter two" stays as it is.
LENGTH = re.compile(rf"\b({_number})(?=[ -](?:second|minute|min|hour|day|week)s?\b)", re.I)
# "Two to four p.m.": the first number is a time too.
RANGE = re.compile(
    rf"\b({_number}|\d{{1,2}})(?: ({_number}))?"
    rf"(?= (?:to|till|until|and) (?:{_number}|\d{{1,2}})(?::\d\d| {_number})? {_half})", re.I
)
CLOCK = re.compile(
    rf"\b(at |by |from |to |until |till |past |between )?({_number}|\d{{1,2}})(?: ({_number}))?(?=( {_half})?(.*))", re.I
)
AFTER_TIME = re.compile(
    r"\s*(?:$|[.,;!?]|(?:today|tonight|tomorrow|on|in|every|and|but|with|for|next|this|remind|to)\b)", re.I
)


def _value(words: str) -> int:
    parts = re.split("[ -]", words.lower())
    return sum(NUMBERS[part] if part in NUMBERS else int(part) for part in parts)


def _clock(match: re.Match) -> str:
    before, hour, minute, half, rest = match.groups()
    is_time = half or (before and AFTER_TIME.match(rest))
    if not is_time or _value(hour) > 24 or (minute and not 10 <= _value(minute) < 60):
        return match[0]
    return f"{before or ''}{_value(hour)}" + (f":{_value(minute)}" if minute else "")


def _range_start(match: re.Match) -> str:
    hour, minute = match.groups()
    if _value(hour) > 24 or (minute and not 10 <= _value(minute) < 60):
        return match[0]
    return f"{_value(hour)}" + (f":{_value(minute)}" if minute else "")


def with_digits(text: str) -> str:
    text = LENGTH.sub(lambda match: str(_value(match[1])), text)
    text = RANGE.sub(_range_start, text)
    return CLOCK.sub(_clock, text)
