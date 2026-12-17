"""Read a direction_hint ("towards X", "from X side") into a direction relative to a place.

Only a small fixed set of phrasings is understood. Anything else is "unresolved", and the resolver
falls back to "away from the origin" with a flag, rather than guessing.
"""

import re
from dataclasses import dataclass
from typing import Literal, Optional

from src.common.normalise import normalise
from src.resolve.aliases import AliasTable

Mode = Literal["toward", "away_from"]

# "away_from" patterns are checked first: "X ki taraf se" (from X's side) contains "X ki taraf" (towards X).
_AWAY_PATTERNS = [
    r"^from (?:the )?(?P<p>.+?) (?:side|end)$",
    r"^(?P<p>.+?) (?:side|end) se$",
    r"^(?P<p>.+?) (?:ki|kee) (?:taraf|or|ore) se$",
    r"^(?P<p>.+?) की (?:तरफ|ओर) से$",
]
_TOWARD_PATTERNS = [
    r"^towards? (?:the )?(?P<p>.+?)(?: side)?$",
    r"^(?P<p>.+?) (?:ki|kee) (?:taraf|or|ore)$",
    r"^(?P<p>.+?) की (?:तरफ|ओर)$",
    r"^(?P<p>.+?) की दिशा में$",
]


@dataclass(frozen=True)
class Direction:
    """A resolved direction. mode None means the hint was absent or not understood."""

    mode: Optional[Mode]
    node: Optional[str]
    hint_present: bool


def _match(patterns: list[str], text: str) -> Optional[str]:
    """Return the captured place text of the first matching pattern."""
    for pattern in patterns:
        found = re.match(pattern, text, flags=re.IGNORECASE)
        if found:
            return found.group("p")
    return None


def parse_direction(hint: Optional[str], aliases: AliasTable) -> Direction:
    """Turn a hint into (mode, place id). Unknown phrasing or place -> mode None."""
    if not hint or not hint.strip():
        return Direction(None, None, hint_present=False)
    text = normalise(hint).strip(" .,;")
    for mode, patterns in (("away_from", _AWAY_PATTERNS), ("toward", _TOWARD_PATTERNS)):
        captured = _match(patterns, text)
        if captured is not None:
            place = aliases.place(captured)
            if place is not None:
                return Direction(mode, place, hint_present=True)  # type: ignore[arg-type]
    return Direction(None, None, hint_present=True)
