"""Finds which scheduled activity the user means."""

import re
from datetime import datetime, timedelta

from app.services.schedule.time_engine import Occurrence

_FILLER = frozenset(
    "a an and at day did do done for from hour i in my of on session some the time to with".split()
)
# Words people use for the same thing.
_SAME = (
    "gym workout exercise yoga lifting run running sport",
    "code coding leetcode dsa problem question",
    "hld lld design",
    "job application apply applied applying",
    "network networking referral",
    "walk walking walked",
    "wake woke waking",
    "sleep slept sleeping bed",
    "bath shower bathed",
    "project build building built",
    "game gaming stream streaming streamed",
    "friend family",
    "review journal",
)
_GROUPS = {word: group.split()[0] for group in _SAME for word in group.split()}

# A block this far ahead cannot have happened yet.
_NOT_YET = timedelta(minutes=90)


def words(text: str) -> set[str]:
    found = set()
    for word in re.findall(r"[a-z]+", text.lower()):
        if word not in _GROUPS and len(word) > 3 and word.endswith("s"):
            word = word[:-1]
        if word not in _FILLER:
            found.add(_GROUPS.get(word, word))
    return found


def find_occurrence(
    name: str,
    message: str,
    occurrences: list[Occurrence],
    now: datetime,
    claims_it_happened: bool,
) -> Occurrence | None:
    wanted = name.strip().lower()
    candidates = [o for o in occurrences if o.activity.name.lower() == wanted]
    if not candidates:
        query = words(name)
        if not query:
            return None
        scores = [(len(query & words(o.activity.name)) / len(query), o) for o in occurrences]
        best = max((score for score, _ in scores), default=0)
        if best < 0.5:
            return None
        candidates = [o for score, o in scores if score == best]

    def distance(o: Occurrence) -> float:
        if o.starts_at <= now < o.ends_at:
            return 0
        return min(abs((o.starts_at - now).total_seconds()), abs((o.ends_at - now).total_seconds()))

    chosen = min(candidates, key=distance)
    # A model may file "played Valorant" under tonight's streaming block. Only
    # accept a block that has not started if the user's own words point to it.
    if (
        claims_it_happened
        and _planned_start(chosen) - now > _NOT_YET
        and not words(message) & words(chosen.activity.name)
    ):
        return None
    return chosen


def _planned_start(o: Occurrence) -> datetime:
    """A block pushed later by rearranging may well have been done at its old time."""
    return min(o.starts_at, o.moved_from or o.starts_at)


def not_that_block(
    block: Occurrence, message: str, said_time: datetime | None, now: datetime
) -> bool:
    """True when a report of something that happened cannot be about this block.

    "I was playing till 2.30" is not tonight's streaming slot, even though both
    are about games. Naming the block, or saying it was done early, overrides this.
    """
    if _planned_start(block) <= now:
        return False
    text = message.lower()
    if block.activity.name.lower() in text or re.search(r"\b(?:already|early)\b", text):
        return False
    if said_time and said_time < block.starts_at - timedelta(minutes=30):
        return True
    return _planned_start(block) - now > _NOT_YET and len(block.activity.name.split()) > 1
