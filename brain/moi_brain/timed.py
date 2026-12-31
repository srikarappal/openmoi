"""When a rule ends. "Nothing bleak tonight" holds until morning, "no politics until Friday" until Friday.

A phrase of time in a rule line is read here, with no model, against the clock at the moment the line is first met.
The line is then written back with its end in plain sight ("* Nothing bleak (until 2027-01-01 06:00)."), so the file
says when the rule stops and reading it again later never moves the end.
"""

import re
from datetime import datetime, timedelta

WEEKDAYS = ("monday", "tuesday", "wednesday", "thursday", "friday", "saturday", "sunday")
COUNTS = {"a": 1, "an": 1, "one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8, "nine": 9, "ten": 10, "twelve": 12}
SPANS = {"minute": timedelta(minutes=1), "hour": timedelta(hours=1), "day": timedelta(days=1), "week": timedelta(weeks=1)}
# The hour a night ends and the hours a morning and an afternoon end.
MORNING, NOON, EVENING = 6, 12, 18
# An end already written out, as this module writes it: (until 2027-01-01 06:00), or a day alone.
WRITTEN = re.compile(r"\s*\(until (\d{4})-(\d{2})-(\d{2})(?: (\d{1,2}):(\d{2}))?\)", re.IGNORECASE)
FOR_A_WHILE = re.compile(rf"\bfor (?:the next )?(\d+|{'|'.join(COUNTS)}) ({'|'.join(SPANS)})s?\b", re.IGNORECASE)
UNTIL_DAY = re.compile(rf"\b(?:until|till) ({'|'.join(WEEKDAYS)})\b", re.IGNORECASE)
UNTIL_CLOCK = re.compile(r"\b(?:until|till) (\d{1,2})(?::(\d{2}))?\s*(am|pm)?(?=\W|$)", re.IGNORECASE)
# A rule that keeps stories back says how long with the same words ("hold politics for 6 hours"): there they are
# the length of the hold, not the end of the rule.
KEEPS_BACK = re.compile(r"^\s*(?:hold|delay|keep back)\b", re.IGNORECASE)
NAMED = re.compile(r"\b(?:for |just |only )?(tonight|this evening|today|this morning|this afternoon|until tomorrow|till tomorrow|this weekend|this week|this month)\b", re.IGNORECASE)


def start_of_day(moment: datetime, days: int = 0) -> datetime:
    return (moment + timedelta(days=days)).replace(hour=0, minute=0, second=0, microsecond=0)


def named_end(name: str, now: datetime) -> datetime:
    """Where a named stretch ends: tonight at six in the morning, today at midnight, this week on Monday."""
    if name in ("tonight", "this evening"):
        return start_of_day(now, 0 if now.hour < MORNING else 1).replace(hour=MORNING)
    if name == "this morning":
        return start_of_day(now).replace(hour=NOON)
    if name == "this afternoon":
        return start_of_day(now).replace(hour=EVENING)
    if name in ("this week", "this weekend"):
        return start_of_day(now, 7 - now.weekday())
    if name == "this month":
        return start_of_day(now.replace(day=1) + timedelta(days=32)).replace(day=1)
    return start_of_day(now, 1)


def tidy(words: str) -> str:
    """What is left of a line once its time was taken out, without the gaps and the stray commas that leaves."""
    joined = re.sub(r"\s+([.,!?])", r"\1", " ".join(words.split()))
    return re.sub(r",+([.!?])", r"\1", joined).strip(" ,")


def spoken_end(line: str, now: datetime) -> tuple[str, datetime] | None:
    """The end a rule line names in passing and the line without those words: "No politics tonight." is
    "No politics." until six tomorrow morning. None when it names no time."""
    if (found := FOR_A_WHILE.search(line)) is not None and not KEEPS_BACK.match(line):
        count = int(found.group(1)) if found.group(1).isdigit() else COUNTS[found.group(1).lower()]
        end = now + count * SPANS[found.group(2).lower()]
    elif (found := UNTIL_DAY.search(line)) is not None:
        ahead = (WEEKDAYS.index(found.group(1).lower()) - now.weekday()) % 7 or 7
        end = start_of_day(now, ahead)
    elif (found := NAMED.search(line)) is not None:
        end = named_end(found.group(1).lower(), now)
    elif (found := UNTIL_CLOCK.search(line)) is not None:
        hour = int(found.group(1)) % 12 + (12 if (found.group(3) or "").lower() == "pm" else 0) if found.group(3) else int(found.group(1))
        if hour > 23 or int(found.group(2) or 0) > 59:
            return None
        end = now.replace(hour=hour, minute=int(found.group(2) or 0), second=0, microsecond=0)
        end += timedelta(days=1) if end <= now else timedelta()
    else:
        return None
    return tidy(f"{line[: found.start()]} {line[found.end() :]}"), end


def written_end(line: str, now: datetime) -> tuple[str, datetime] | None:
    """The end a line carries written out, and the line without it; None when it carries none or one that is no
    date. The clock's own zone is the zone the end was written in."""
    found = WRITTEN.search(line)
    if found is None:
        return None
    try:
        end = now.replace(year=int(found.group(1)), month=int(found.group(2)), day=int(found.group(3)), hour=int(found.group(4) or 0), minute=int(found.group(5) or 0), second=0, microsecond=0)
    except ValueError:
        return None
    return tidy(f"{line[: found.start()]}{line[found.end() :]}"), end


def with_end(words: str, end: datetime) -> str:
    """A rule line with its end in plain sight, before its closing mark."""
    mark = words[-1] if words[-1:] in ".!?" else ""
    return f"{words.removesuffix(mark).rstrip()} (until {end:%Y-%m-%d %H:%M}){mark or '.'}"


def timed(line: str, now: datetime) -> tuple[str, datetime | None, str]:
    """A rule line as the compiler needs it: the words of the rule, when it ends (None for a rule with no end) and
    the line as it should stand in the file. now is the clock in your own zone."""
    if (written := written_end(line, now)) is not None:
        return written[0], written[1], line
    if (spoken := spoken_end(line, now)) is not None and len(spoken[0]) >= 3:
        return spoken[0], spoken[1], with_end(spoken[0], spoken[1])
    return line, None, line
