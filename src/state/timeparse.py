"""Resolve a mention's time_text into reported_at, relative to the advisory's published_at (IST).

Rule (see CLAUDE.md section 7):
- reported_at is when the information was true *as reported*. A "since ..." phrase says when a
  condition started, not when it was reported, so reported_at stays published_at and the start is
  kept in effective_from. Otherwise a fresh advisory saying "closed since morning" would sort behind
  an older advisory from 08:00.
- An explicit earlier date or "yesterday" (without "since") means the information is as of then:
  reported_at is 00:00 IST of that date (date-only, the earliest reading, so it never overrides a
  report from later that day).
- Nothing reported_at is ever later than published_at.
- Ambiguous words ("kal", which means both yesterday and tomorrow) are not interpreted.

IST is a fixed +05:30 offset (India has no daylight saving), which avoids a tz database dependency.
"""

import re
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from typing import Optional

from src.common.normalise import normalise

IST = timezone(timedelta(hours=5, minutes=30), "IST")
MORNING = time(6, 0)

_MONTHS = {
    "jan": 1, "feb": 2, "mar": 3, "apr": 4, "may": 5, "jun": 6,
    "jul": 7, "aug": 8, "sep": 9, "oct": 10, "nov": 11, "dec": 12,
    "जनवरी": 1, "फरवरी": 2, "फ़रवरी": 2, "मार्च": 3, "अप्रैल": 4, "मई": 5, "जून": 6, "जुलाई": 7,
    "अगस्त": 8, "सितंबर": 9, "सितम्बर": 9, "अक्टूबर": 10, "नवंबर": 11, "नवम्बर": 11,
    "दिसंबर": 12, "दिसम्बर": 12,
}
_MONTH_ALT = "|".join(sorted((re.escape(k) for k in _MONTHS), key=len, reverse=True))
_YEAR = r"(?:\s*((?:19|20)\d{2})(?!\d)(?!\s*(?:hrs|hours|hr)\b))?"  # "1430 hrs" is a time, not a year
_DAY_MONTH = re.compile(rf"(?<!\d)(\d{{1,2}})(?:st|nd|rd|th)?\s*({_MONTH_ALT})\w*\.?,?{_YEAR}", re.I)
_MONTH_DAY = re.compile(rf"\b({_MONTH_ALT})\w*\.?\s+(\d{{1,2}})(?:st|nd|rd|th)?,?{_YEAR}", re.I)
_NUMERIC = re.compile(r"(?<!\d)(\d{1,2})[./-](\d{1,2})[./-](\d{4}|\d{2})(?!\d)")
_CLOCK_12 = re.compile(r"(?<!\d)(\d{1,2})(?:[:.](\d{2}))?\s*(a\.?m\.?|p\.?m\.?)(?![a-z])", re.I)
_CLOCK_24 = re.compile(r"(?<!\d)(\d{2})[:.]?(\d{2})\s*(?:hrs|hours|hr)\b", re.I)

_MORNING_WORDS = ("morning", "subah", "सुबह")
_YESTERDAY_WORDS = ("yesterday", "बीते दिन", "गत दिवस", "pichhle din")
_TODAY_WORDS = ("today", "aaj", "आज", "tonight", "this morning", "this evening")


@dataclass(frozen=True)
class ResolvedTime:
    """reported_at plus the rule used, so the UI can say how the time was derived."""

    reported_at: datetime
    rule: str
    effective_from: Optional[datetime] = None


def _contains(text: str, words: tuple[str, ...]) -> bool:
    """Whole-word-ish containment for Latin words, plain containment for Devanagari."""
    return any(re.search(rf"(?<!\w){re.escape(w.strip())}(?!\w)", text) for w in words)


def _is_since(text: str) -> bool:
    """True for "since ...", "... se", "... से"."""
    return bool(re.search(r"(?<!\w)since(?!\w)", text)) or bool(re.search(r"(?<!\w)(se|से)(?!\w)", text))


def _year_for(day: int, month: int, year: Optional[int], published: date) -> Optional[date]:
    """Build a date. A missing year takes whichever of this or last year is nearest to published,
    so "30 Dec" in a 2 Jan advisory is last year, but "20 Jan" in a 5 Jan advisory stays in the future
    (and is then ignored as a report time)."""
    years = [year + 2000 if year < 100 else year] if year is not None else [published.year, published.year - 1]
    candidates = []
    for y in years:
        try:
            candidates.append(date(y, month, day))
        except ValueError:  # 31 Feb, or 29 Feb in a non-leap year
            continue
    return min(candidates, key=lambda d: abs((d - published).days), default=None)


def _month(name: str) -> int:
    """Month number from an English (first 3 letters) or Hindi month name."""
    return _MONTHS[name.lower()[:3]] if name.isascii() else _MONTHS[name]


def _year(text: Optional[str]) -> Optional[int]:
    """Year group of a regex match, if present."""
    return int(text) if text else None


def parse_date(text: str, published: date) -> Optional[date]:
    """First explicit date in text (day-first, Indian order), or None."""
    for pattern, order in ((_NUMERIC, "dmy"), (_DAY_MONTH, "dmy_name"), (_MONTH_DAY, "mdy_name")):
        found = pattern.search(text)
        if not found:
            continue
        if order == "dmy":
            day, month, year = int(found[1]), int(found[2]), int(found[3])
        elif order == "dmy_name":
            day, month, year = int(found[1]), _month(found[2]), _year(found[3])
        else:
            month, day, year = _month(found[1]), int(found[2]), _year(found[3])
        parsed = _year_for(day, month, year, published)
        if parsed:
            return parsed
    return None


def parse_clock(text: str) -> Optional[time]:
    """First unambiguous clock time ("10 AM", "4:30 p.m.", "1430 hrs"), or None."""
    found = _CLOCK_12.search(text)
    if found:
        hour, minute = int(found[1]) % 12, int(found[2] or 0)
        if found[3].lower().startswith("p"):
            hour += 12
        return time(hour, minute) if hour < 24 and minute < 60 else None
    found = _CLOCK_24.search(text)
    if found and int(found[1]) < 24 and int(found[2]) < 60:
        return time(int(found[1]), int(found[2]))
    return None


def _at(day: date, clock: time) -> datetime:
    """A datetime in IST."""
    return datetime.combine(day, clock, tzinfo=IST)


def _since(text: str, published: datetime, pub_day: date) -> ResolvedTime:
    """A "since ..." phrase: reported at publish time, with when the condition started."""
    if _contains(text, _MORNING_WORDS):
        return ResolvedTime(published, "since_morning", min(_at(pub_day, MORNING), published))
    if _contains(text, _YESTERDAY_WORDS):
        return ResolvedTime(published, "since_yesterday", _at(pub_day - timedelta(days=1), time(0)))
    day = parse_date(text, pub_day)
    if day is not None:
        return ResolvedTime(published, "since_date", min(_at(day, parse_clock(text) or time(0)), published))
    clock = parse_clock(text)
    if clock is not None:
        return ResolvedTime(published, "since_clock", min(_at(pub_day, clock), published))
    return ResolvedTime(published, "since_unparsed")


def resolve_time(time_text: Optional[str], published_at: datetime) -> ResolvedTime:
    """Resolve time_text to reported_at (never later than published_at)."""
    if published_at.tzinfo is None:
        raise ValueError("published_at must be timezone-aware")
    published = published_at.astimezone(IST)
    pub_day = published.date()
    if not time_text or not time_text.strip():
        return ResolvedTime(published, "published_at")
    text = normalise(time_text).casefold()
    if _is_since(text):
        return _since(text, published, pub_day)
    if _contains(text, _YESTERDAY_WORDS):
        return ResolvedTime(_at(pub_day - timedelta(days=1), time(0)), "yesterday_date_only")
    day = parse_date(text, pub_day)
    clock = parse_clock(text)
    if day is not None and day > pub_day:
        return ResolvedTime(published, "future_date_ignored")
    if day is not None and day < pub_day:
        return ResolvedTime(_at(day, clock or time(0)), "explicit_date" if clock else "explicit_date_only")
    if clock is not None:
        moment = _at(pub_day, clock)
        return ResolvedTime(moment, "clock_time") if moment <= published else ResolvedTime(published, "clock_after_publish_ignored")
    if day == pub_day or _contains(text, _TODAY_WORDS):
        return ResolvedTime(published, "today")
    return ResolvedTime(published, "unparsed_fallback")
