"""Times, durations and percentages that the user actually said.

A model will happily fill in a time nobody mentioned. So its values are only used
to pick between things found in the message itself; if the message has none, the
answer is None.
"""

import re
from dataclasses import dataclass
from datetime import datetime, time, timedelta

_NOT_A_CLOCK = r"percent|hours?|hrs?|minutes?|mins?|problems?|questions?|km|people|times"
_CLOCK = re.compile(
    r"\b(?:"
    r"(?P<h1>\d{1,2})[:.](?P<m1>[0-5]\d)(?:\s*(?P<ap1>[ap])\.?m\b\.?)?"
    r"|(?P<h2>\d{1,2})\s*(?P<ap2>[ap])\.?m\b\.?"
    r"|(?:at|around|by|since|till|until|from)\s+(?P<h3>\d{1,2})"
    rf"(?![\d:.%a-z])(?!\s*(?:{_NOT_A_CLOCK})\b)"
    r"|(?P<noon>noon|midday)\b"
    r"|(?P<midnight>midnight)\b"
    r")",
    re.IGNORECASE,
)
_SAYS_NOW = re.compile(r"\b(?:now|just|starting|about to|going to|gonna|heading)\b", re.IGNORECASE)

_WORDS = {
    "half an": 0.5,
    "a": 1,
    "an": 1,
    "one": 1,
    "two": 2,
    "three": 3,
    "four": 4,
    "five": 5,
    "six": 6,
    "seven": 7,
    "eight": 8,
    "nine": 9,
    "ten": 10,
    "fifteen": 15,
    "twenty": 20,
    "thirty": 30,
    "forty five": 45,
    "forty": 40,
}
_AMOUNT = r"\d+(?:\.\d+)?|" + "|".join(sorted(_WORDS, key=len, reverse=True))
_DURATION = re.compile(
    rf"\b(?P<n>{_AMOUNT})[\s-]*(?P<unit>hours?|hrs?|h|minutes?|mins?)\b(?P<half>\s+and\s+a\s+half)?",
    re.IGNORECASE,
)


@dataclass(frozen=True)
class ClockMention:
    hour: int
    minute: int
    meridiem: str | None  # "a", "p" or None when the user did not say


def clock_mentions(text: str) -> list[ClockMention]:
    found = []
    for match in _CLOCK.finditer(text):
        if match["noon"]:
            found.append(ClockMention(12, 0, "p"))
        elif match["midnight"]:
            found.append(ClockMention(12, 0, "a"))
        else:
            hour = int(match["h1"] or match["h2"] or match["h3"])
            meridiem = (match["ap1"] or match["ap2"] or "").lower() or None
            if hour <= 23 and not (meridiem and not 1 <= hour <= 12):
                found.append(ClockMention(hour, int(match["m1"] or 0), meridiem))
    return found


def _to_datetime(mention: ClockMention, now: datetime, near: datetime | None) -> datetime:
    """Turn "9" into a real instant: in the past, and closest to when it was planned."""
    if mention.meridiem:
        hours = [mention.hour % 12 + (12 if mention.meridiem == "p" else 0)]
    elif mention.hour == 0 or mention.hour > 12:
        hours = [mention.hour]
    else:
        hours = [mention.hour % 12, mention.hour % 12 + 12]
    candidates = [
        datetime.combine(now.date() - timedelta(days=back), time(h, mention.minute), now.tzinfo)
        for back in (0, 1)
        for h in hours
    ]
    past = [c for c in candidates if c <= now + timedelta(minutes=5)]
    pool = past or candidates
    if near is None:
        return max(pool) if past else min(pool)
    return min(pool, key=lambda c: abs((c - near).total_seconds()))


def stated_time(
    message: str, claimed: str | None, only_update: bool, now: datetime, near: datetime | None
) -> datetime | None:
    """When the user says it happened, in local time, or None if they did not say."""
    mentions = clock_mentions(message)
    if not mentions:
        return now if only_update and _SAYS_NOW.search(message) else None

    chosen = None
    match = re.fullmatch(r"\s*(\d{1,2}):(\d{2}).*", claimed or "")
    if match:
        hour, minute = int(match[1]) % 12, int(match[2])
        chosen = next((m for m in mentions if m.hour % 12 == hour and m.minute == minute), None)
    if chosen is None and only_update and len(mentions) == 1:
        chosen = mentions[0]
    return _to_datetime(chosen, now, near) if chosen else None


def stated_durations(message: str) -> list[int]:
    found: list[tuple[int, int, int]] = []  # minutes, start, end
    for match in _DURATION.finditer(message):
        text = " ".join(match["n"].lower().replace("-", " ").split())
        amount = _WORDS.get(text) or float(text)
        in_hours = match["unit"].lower().startswith("h")
        if match["half"]:
            amount += 0.5
        minutes = round(amount * 60 if in_hours else amount)
        # "1 hour 30 minutes" is one duration, not two.
        if found and message[found[-1][2] : match.start()].strip().lower() in ("", "and"):
            previous = found.pop()
            found.append((previous[0] + minutes, previous[1], match.end()))
        else:
            found.append((minutes, match.start(), match.end()))
    return [minutes for minutes, _, _ in found if 0 < minutes <= 24 * 60]


def stated_duration(message: str, claimed: int | None, only_update: bool) -> int | None:
    found = stated_durations(message)
    if claimed in found:
        return claimed
    return found[0] if only_update and len(found) == 1 else None


def stated_percentage(message: str, claimed: int | None) -> int | None:
    found = [int(n) for n in re.findall(r"(\d{1,3})\s*(?:%|percent)", message)]
    if re.search(r"\bhalf(?:way)?\b(?!\s+an?\s+hour)", message, re.IGNORECASE):
        found.append(50)
    found = [n for n in found if 0 <= n <= 100]
    if claimed in found:
        return claimed
    return found[0] if len(found) == 1 else None


def upcoming_time(mention: ClockMention, now: datetime) -> datetime:
    """The next time today that "6" or "6pm" means, for moving something to it."""
    if mention.meridiem:
        hours = [mention.hour % 12 + (12 if mention.meridiem == "p" else 0)]
    elif mention.hour == 0 or mention.hour > 12:
        hours = [mention.hour]
    else:
        hours = [mention.hour % 12, mention.hour % 12 + 12]
    options = [now.replace(hour=h, minute=mention.minute, second=0, microsecond=0) for h in hours]
    ahead = [t for t in options if t > now]
    return min(ahead) if ahead else max(options)
