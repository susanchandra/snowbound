"""Status keywords used to spot sentences that may carry more than one claim (multi_claim).

This never decides a status. It only says "this sentence mentions more than one kind of status, so a
human should check which status goes with which stretch". False positives cost a few seconds of
review; false negatives are caught by eval. The Hindi lists need native-speaker review.
"""

import re
from typing import NamedTuple

from src.common.normalise import normalise

_LATIN = {
    # Not "close" ("close to X") or "block" (an administrative block, e.g. "Lahaul block").
    "closed": [r"closed", r"closure", r"blocked", r"shut", r"suspended", r"band", r"bandh"],
    "open": [r"(?:re)?open(?:ed|s)?", r"restored", r"bahal", r"plying", r"resumed"],
    "restricted": [r"4x4", r"4wd", r"four[- ]wheel[- ]drive", r"chains?", r"one[- ]way", r"emergency"],
}
_DEVANAGARI = {
    "closed": ["बंद", "अवरुद्ध", "ठप"],
    "open": ["बहाल", "खुल", "सुचारू"],
    "restricted": ["4x4", "फोर बाई फोर", "चेन", "वन वे", "आपातकालीन"],
}


class KeywordHit(NamedTuple):
    """A status keyword found in a sentence, with its position for highlighting."""

    category: str  # closed | open | restricted
    text: str
    start: int
    end: int


def _patterns() -> list[tuple[str, re.Pattern]]:
    """Compiled patterns: Latin words need word boundaries, Devanagari stems do not."""
    compiled = [(cat, re.compile(rf"(?<![\w-])(?:{'|'.join(words)})(?![\w])", re.IGNORECASE))
                for cat, words in _LATIN.items()]
    compiled += [(cat, re.compile("|".join(re.escape(w) for w in words))) for cat, words in _DEVANAGARI.items()]
    return compiled


_PATTERNS = _patterns()


def status_keywords(sentence: str) -> list[KeywordHit]:
    """Every status keyword in the (normalised) sentence, ordered by position."""
    text = normalise(sentence)
    hits = {(m.start(), m.end()): KeywordHit(cat, m.group(), m.start(), m.end())
            for cat, pattern in _PATTERNS for m in pattern.finditer(text)}
    return sorted(hits.values(), key=lambda h: (h.start, h.end))


def status_categories(sentence: str) -> set[str]:
    """Which kinds of status the sentence mentions."""
    return {h.category for h in status_keywords(sentence)}
