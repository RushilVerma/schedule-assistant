"""Plain requests the app can act on by itself, without asking the model."""

import re
from dataclasses import dataclass

from app.services.chat.evidence import clock_mentions, stated_durations


@dataclass(frozen=True)
class Command:
    kind: str  # next, undo, reset, replan, delay, move, later, tomorrow
    target: str = ""  # which activity or record
    when: str = ""
    minutes: int = 0


_POLITE = r"(?:(?:please|pls|can you|could you|ok|okay|no)[, ]+)*"
_UNDO = re.compile(
    rf"{_POLITE}(?:(?:undo|revert)(?: (?:that|it|this|the last (?:one|change|thing|update)))?"
    r"|that(?:'s| is| was) wrong)(?: please)?"
)
_UNDO_ONE = re.compile(
    rf"{_POLITE}(?:undo|revert|remove) (?:the |that |my )?(?P<what>[a-z][a-z /+&'-]{{2,60}}?)"
    r"(?: (?:entry|record|one|update|please))*"
)
_NEXT = re.compile(
    r"(?:(?:so|ok|okay|and|hey)[, ]+)?(?:now what|what(?:'s| is)? (?:next|now)"
    r"|what (?:should|do) i (?:do|work on)(?: right)?(?: now| next)?)"
)
_RESET = re.compile(
    r"\b(?:reset|restore)\b.{0,20}\b(?:plan|schedule|day|timetable)\b"
    r"|\b(?:back to|use) (?:my |the )?original (?:plan|schedule|timetable)\b"
)
_MOVE = re.compile(
    rf"{_POLITE}(?:move|shift|push|reschedule|postpone) (?:my |the )?(?P<what>.+?)"
    r" (?:to|at|till|until) (?P<when>.+?)(?: please| today)?"
)
_LATER = re.compile(
    rf"{_POLITE}(?:(?:i(?:'ll| will)|will|let me) do (?:my |the )?(?P<a>.+?)"
    r"|(?:do|move|push|postpone) (?:my |the )?(?P<b>.+?)(?: to| for)?)"
    r" later(?: today| on)?"
)
_DELAY = re.compile(
    r"\b(?:running|i'?m|i am)\b.{0,25}\blate\b"
    r"|\b(?:push|delay|shift)\b.{0,25}\b(?:everything|all|day|schedule|plan)\b"
)
_REPLAN = re.compile(
    r"\b(?:re-?arrange|re-?plan|re-?schedule|re-?organi[sz]e|adjust|rework|fix|arrange)\b"
    r".{0,30}\b(?:day|schedule|plan|rest|everything|things|tasks|items|timetable)\b"
    r"|\b(?:i'?m|i am|running) (?:really |way |so |very )?(?:late|behind)\b"
    r"|^(?:please )?(?:re-?arrange|re-?plan|re-?schedule)\b"
)
# A message that also reports something has to be read properly, not just obeyed.
_REPORTS = re.compile(
    r"\b(?:woke|finished|completed|done|played|playing|applied|did|skipped|was|had|went)\b"
)


def _normalise(message: str) -> str:
    return " ".join(message.lower().replace("’", "'").split()).rstrip(".!? ")


def wants_replan(message: str) -> bool:
    return bool(_REPLAN.search(_normalise(message)))


def parse_command(message: str) -> Command | None:
    text = _normalise(message)
    if _NEXT.fullmatch(text):
        return Command("next")
    if _UNDO.fullmatch(text):
        return Command("undo")
    if _RESET.search(text):
        return Command("reset")
    if match := _UNDO_ONE.fullmatch(text):
        return Command("undo", target=match["what"])
    if match := _LATER.fullmatch(text):
        return Command("later", target=match["a"] or match["b"])
    if match := _MOVE.fullmatch(text):
        when = match["when"]
        if "tomorrow" in when:
            return Command("tomorrow", target=match["what"])
        if clock_mentions(f"at {when}"):
            return Command("move", target=match["what"], when=when)
    if _REPORTS.search(text):
        return None
    durations = stated_durations(text)
    if durations and _DELAY.search(text):
        return Command("delay", minutes=durations[0])
    if _REPLAN.search(text):
        return Command("replan")
    return None
