"""Guest-facing wording for an edge's state. The only place this wording is produced.

Rules: never "safe", never "open". The best case is "No closure reported since <time>, per <source>".
Free text copied from a source (restriction "other") is shown in quotes so it reads as the source's
words, not ours.
"""

from datetime import datetime, timedelta
from typing import Optional

from src.state.events import Event
from src.state.fold import EdgeState
from src.state.timeparse import IST

_VEHICLE = {"4x4": "4x4 only", "4x4_chains": "4x4 with chains only", "emergency_only": "emergency vehicles only"}


def fmt_time(moment: datetime) -> str:
    """'Tue 05 Dec 09:00' in IST."""
    return moment.astimezone(IST).strftime("%a %d %b %H:%M")


def fmt_date(moment: datetime) -> str:
    """'05 Dec 2026' in IST."""
    return moment.astimezone(IST).strftime("%d %b %Y")


def fmt_age(age: timedelta) -> str:
    """'30 h' under two days, else '3 days'."""
    hours = int(age.total_seconds() // 3600)
    return f"{hours} h" if hours < 48 else f"{hours // 24} days"


def restriction_text(event: Event) -> str:
    """'4x4 with chains only, one-way, 10 AM to 2 PM' from the event's restriction and window."""
    parts: list[str] = []
    r = event.restriction or {}
    if r.get("vehicle"):
        parts.append(_VEHICLE[r["vehicle"]])
    if r.get("one_way"):
        parts.append("one-way")
    if r.get("other"):
        parts.append(f"\"{r['other']}\"")
    if event.time_window:
        parts.append(event.time_window)
    return ", ".join(parts) or "conditions apply"


def _source(event: Event) -> str:
    """'per Lahaul-Spiti Police' or the source type if no publisher name is stored."""
    return f"per {event.publisher or event.source_type.replace('_', ' ')}"


def _since_note(event: Event) -> Optional[str]:
    """'since about 06:00 (per 10:00 report)' when the source gave a start time."""
    if event.effective_from is None:
        return None
    start = event.effective_from.astimezone(IST)
    report = event.reported_at.astimezone(IST)
    start_text = start.strftime("%H:%M") if start.date() == report.date() else start.strftime("%d %b")
    return f"since about {start_text} (per {report.strftime('%H:%M')} report)"


def headline(event: Event) -> str:
    """The main line for an event, before any staleness note."""
    when, source = fmt_time(event.reported_at), _source(event)
    if event.status == "CLOSED" and event.duration_class == "seasonal":
        return f"Seasonal closure, announced {fmt_date(event.reported_at)}, {source}"
    if event.status == "CLOSED":
        return f"Closed as of {when}, {source}"
    if event.status == "RESTRICTED":
        return f"Restricted ({restriction_text(event)}) as of {when}, {source}"
    return f"No closure reported since {when}, {source}"


def describe(state: EdgeState) -> str:
    """Full guest line for one edge: headline, start time if known, and staleness."""
    if state.event is None:
        return "No information"
    parts = [headline(state.event)]
    since = _since_note(state.event)
    if since:
        parts.append(since)
    if state.stale and state.age is not None:
        parts.append(f"({fmt_age(state.age)} old, may have changed)")
    return " ".join(parts)
