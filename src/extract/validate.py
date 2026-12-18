"""Deterministic checks on extracted mentions. No AI here.

A mention is accepted only if:
1. its fields match its kind (e.g. a span has both from and to),
2. its evidence is in the advisory (after normalisation) and is a whole sentence or line there,
   not a fragment (a fragment can drop a "not": "not closed beyond Sissu" -> "closed beyond Sissu"),
3. the evidence says more than just a place name,
4. every place name it uses appears in its own evidence,
5. it does not duplicate or contradict another mention with the same evidence and places.

6. (flag, not reject) multi_claim: the evidence may carry more than one claim; see flag_multi_claim.

Known limit: when one sentence names two stretches with different statuses, code cannot tell which
status belongs to which stretch. Such mentions are accepted but flagged multi_claim, so the operator
checks the pairing; eval measures how often it goes wrong.
"""

import unicodedata
from dataclasses import dataclass, field
from typing import Any, Optional

from src.common.normalise import name_key, normalise, normalise_keep_breaks
from src.extract.schema import Mention
from src.extract.status_words import status_keywords

MIN_EVIDENCE_CHARS = 10  # A one-word "evidence" like "closed" proves nothing.
MIN_NON_PLACE_CHARS = 3  # Evidence minus its place names must still say something.

_TERMINATORS = ".!?;।॥"  # includes Devanagari danda । and double danda ॥
_START_AFTER = _TERMINATORS + ":"
_START_AFTER_SPACE = _TERMINATORS + ":"
_BULLETS = "-*•)"  # "- ", "* ", "• ", "1) " count only at the start of a line
_STATUS_RANK = {"closed": 0, "restricted": 1, "open": 2}  # lower = warns more


@dataclass(frozen=True)
class Rejection:
    """A mention that failed validation, with a reason code and a human-readable detail."""

    reason: str  # schema | shape | rejected_evidence | partial_sentence | place_not_in_evidence
    #              | duplicate | conflicting_duplicate
    detail: str
    mention: Optional[Mention] = None
    raw: Optional[dict[str, Any]] = None  # set when the mention did not even parse


@dataclass(frozen=True)
class ValidatedMention:
    """An accepted mention plus any flags the operator should see.

    highlights: (start, end, category) spans in the normalised evidence, for multi_claim review.
    """

    mention: Mention
    flags: tuple[str, ...] = field(default_factory=tuple)
    highlights: tuple[tuple[int, int, str], ...] = field(default_factory=tuple)


def shape_errors(m: Mention) -> list[str]:
    """Return problems with the mention's fields for its kind; empty if the shape is valid."""
    errors: list[str] = []
    if m.kind == "span":
        if not m.from_ or not m.to:
            errors.append("span needs both from and to")
        if m.place:
            errors.append("span must not set place")
    elif m.kind in ("point", "beyond", "upto"):
        if not m.place:
            errors.append(f"{m.kind} needs place")
        if m.from_ or m.to:
            errors.append(f"{m.kind} must not set from/to")
    elif m.kind == "road":
        if not m.road:
            errors.append("road needs road")
        if m.place or m.from_ or m.to:
            errors.append("road must not set place/from/to (use beyond/upto/span with road)")
    return errors


def places_of(m: Mention) -> list[str]:
    """Return the place names a mention uses, as written."""
    return [p for p in (m.from_, m.to, m.place) if p]


def _starts_clean(text: str, i: int) -> bool:
    """True if position i in text is the start of a sentence, line or bullet item."""
    if i == 0:
        return True
    prev = text[i - 1]
    if prev == "\n" or prev in _START_AFTER:
        return True
    if prev in "\"'" and _starts_clean(text, i - 1):  # a quoted line or sentence: "No vehicles ..."
        return True
    if prev != " " or i < 2:
        return False
    before = text[i - 2]
    if before in _START_AFTER_SPACE or before == "\n":
        return True
    return before in _BULLETS and _line_start_bullet(text, i - 2)


def _line_start_bullet(text: str, k: int) -> bool:
    """True if the bullet character at k begins its line (optionally after a number, as in "1)")."""
    j = k - 1
    while j >= 0 and text[j].isdigit():
        j -= 1
    return j < 0 or text[j] == "\n"


def _ends_clean(text: str, j: int, evidence: str) -> bool:
    """True if the evidence ending at position j (exclusive) ends a sentence or line."""
    if j == len(text) or evidence[-1] in _TERMINATORS:
        return True
    return text[j] == "\n" or text[j] in _TERMINATORS


def is_whole_unit(evidence: str, source_flat: str, source_breaks: str) -> bool:
    """True if some occurrence of evidence in the source starts and ends on a boundary."""
    start = source_flat.find(evidence)
    while start != -1:
        end = start + len(evidence)
        if _starts_clean(source_breaks, start) and _ends_clean(source_breaks, end, evidence):
            return True
        start = source_flat.find(evidence, start + 1)
    return False


def content_chars(text: str) -> int:
    """Count letters, marks and digits (so Devanagari vowel signs count)."""
    return sum(1 for ch in text if unicodedata.category(ch)[0] in "LMN")


def check_mention(m: Mention, source_flat: str, source_breaks: str) -> Optional[Rejection]:
    """Validate one mention against the normalised advisory text (both variants)."""
    errors = shape_errors(m)
    if errors:
        return Rejection("shape", "; ".join(errors), m)

    evidence = normalise(m.evidence)
    if len(evidence) < MIN_EVIDENCE_CHARS:
        return Rejection("rejected_evidence", f"evidence shorter than {MIN_EVIDENCE_CHARS} chars", m)
    if evidence not in source_flat:
        return Rejection("rejected_evidence", "evidence is not a substring of the advisory", m)
    if not is_whole_unit(evidence, source_flat, source_breaks):
        return Rejection("partial_sentence", "evidence is a fragment, not a whole sentence or line", m)

    remainder = evidence
    for place in places_of(m):
        place_norm = normalise(place)
        if place_norm not in evidence:
            return Rejection("place_not_in_evidence", f"'{place}' is not in the evidence sentence", m)
        remainder = remainder.replace(place_norm, " ")
    if content_chars(remainder) < MIN_NON_PLACE_CHARS:
        return Rejection("rejected_evidence", "evidence is only a place name", m)
    return None


def _group_key(m: Mention) -> tuple:
    """Mentions with the same key make the same claim about the same place(s)."""
    return (normalise(m.evidence), m.kind, tuple(name_key(p) for p in places_of(m)), name_key(m.road or ""))


def resolve_duplicates(mentions: list[Mention]) -> tuple[list[ValidatedMention], list[Rejection]]:
    """Drop exact duplicates; for contradictions keep the reading that warns more, flagged.

    Order of the kept mentions follows their first appearance.
    """
    groups: dict[tuple, list[Mention]] = {}
    for m in mentions:
        groups.setdefault(_group_key(m), []).append(m)

    kept: dict[int, ValidatedMention] = {}
    rejected: list[Rejection] = []
    for group in groups.values():
        statuses = {m.status for m in group}
        winner = min(group, key=lambda m: _STATUS_RANK[m.status])  # min keeps the first on ties
        flags = ("conflicting_duplicate",) if len(statuses) > 1 else ()
        kept[id(winner)] = ValidatedMention(winner, flags)
        for m in group:
            if m is winner:
                continue
            reason = "conflicting_duplicate" if m.status != winner.status else "duplicate"
            rejected.append(Rejection(reason, f"same evidence and places as a kept '{winner.status}' mention", m))
    ordered = [kept[id(m)] for m in mentions if id(m) in kept]
    return ordered, rejected


def open_with_restriction(m: Mention, hits: list) -> bool:
    """True when "open" and restriction words in one sentence are one RESTRICTED claim.

    "Open for 4x4 with chains only" says one thing: the stretch is restricted. That holds only when
    the sentence has no closure word, exactly one "open" word (two could be two stretches), and the
    mention itself carries the restriction (status restricted, or open with a restriction or time
    window). Anything else stays multi_claim.
    """
    kinds = [h.category for h in hits]
    if set(kinds) != {"open", "restricted"} or kinds.count("open") != 1:
        return False
    has_restriction = (m.restriction is not None and not m.restriction.is_empty()) or bool(m.time_window)
    return m.status == "restricted" or (m.status == "open" and has_restriction)


def flag_multi_claim(accepted: list[ValidatedMention]) -> list[ValidatedMention]:
    """Flag mentions whose evidence may carry more than one claim. Flags only; never rejects.

    A mention is multi_claim if its evidence mentions more than one kind of status (closed / open /
    restricted keywords, English or Hindi) - except one "open" plus restriction words carried by the
    mention itself (open_with_restriction) - or if another accepted mention uses the same evidence with
    a different status (one sentence, several stretches, different statuses).
    """
    statuses_by_evidence: dict[str, set[str]] = {}
    for v in accepted:
        statuses_by_evidence.setdefault(normalise(v.mention.evidence), set()).add(v.mention.status)
    flagged = []
    for v in accepted:
        hits = status_keywords(v.mention.evidence)
        several_kinds = len({h.category for h in hits}) > 1 and not open_with_restriction(v.mention, hits)
        shared = len(statuses_by_evidence[normalise(v.mention.evidence)]) > 1
        if several_kinds or shared:
            spans = tuple((h.start, h.end, h.category) for h in hits)
            v = ValidatedMention(v.mention, v.flags + ("multi_claim",), spans)
        flagged.append(v)
    return flagged


def validate_mentions(source_text: str, mentions: list[Mention]) -> tuple[list[ValidatedMention], list[Rejection]]:
    """Split mentions into (accepted, rejected). Accepted keep their original order."""
    source_flat = normalise(source_text)
    source_breaks = normalise_keep_breaks(source_text)
    passed: list[Mention] = []
    rejected: list[Rejection] = []
    for m in mentions:
        rejection = check_mention(m, source_flat, source_breaks)
        if rejection is None:
            passed.append(m)
        else:
            rejected.append(rejection)
    accepted, dup_rejections = resolve_duplicates(passed)
    return flag_multi_claim(accepted), rejected + dup_rejections
