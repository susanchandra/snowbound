"""Fold the event log into a status per edge at any moment T (CLAUDE.md sections 8–9).

- Only events with reported_at <= T count.
- Retracted publishes are excluded at every T: the time slider shows today's best knowledge of the
  moment T, not what the page happened to show at T.
- Newest reported_at wins; ties go to the more authoritative source, then the later publish
  (recorded_at), then event_id, so the result never depends on input order.
- Past its fresh window a status is shown faded with its age. UNKNOWN only when an edge has no events.
"""

from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Iterable, Optional

from src.state.events import Event, Retraction
from src.state.staleness import StalenessRules

AUTHORITY = {"district_admin": 3, "police_post": 3, "pwd": 2, "bro": 2, "news_report": 1}


@dataclass(frozen=True)
class EdgeState:
    """What the guest view shows for one edge at one moment."""

    edge_id: str
    status: str  # CLOSED | RESTRICTED | NO_CLOSURE_REPORTED | UNKNOWN
    event: Optional[Event]
    age: Optional[timedelta]
    fresh_for: Optional[timedelta]
    stale: bool


def sort_key(event: Event) -> tuple:
    """Total order used to pick the winning event."""
    return (event.reported_at, AUTHORITY[event.source_type], event.recorded_at, event.event_id)


def retracted_publishes(retractions: Iterable[Retraction]) -> set[str]:
    """Publish ids that have been retracted (at any time)."""
    return {r.publish_id for r in retractions}


def _require_aware(moment: datetime) -> None:
    """Comparing naive and aware datetimes is a bug; refuse naive ones."""
    if moment.tzinfo is None:
        raise ValueError("as_of must be timezone-aware")


def latest_event(events: Iterable[Event], edge_id: str, as_of: datetime, retracted: set[str]) -> Optional[Event]:
    """The winning event for an edge at as_of, or None."""
    _require_aware(as_of)
    candidates = [e for e in events
                  if e.edge_id == edge_id and e.reported_at <= as_of and e.publish_id not in retracted]
    return max(candidates, key=sort_key, default=None)


def edge_state(edge_id: str, event: Optional[Event], as_of: datetime, rules: StalenessRules) -> EdgeState:
    """Status, age and freshness for one edge."""
    if event is None:
        return EdgeState(edge_id, "UNKNOWN", None, None, None, stale=False)
    age = as_of - event.reported_at
    window = rules.fresh_for(event.status, event.duration_class)
    return EdgeState(edge_id, event.status, event, age, window, stale=age > window)


def state_at(events: list[Event], retractions: list[Retraction], edge_ids: Iterable[str],
             as_of: datetime, rules: StalenessRules) -> dict[str, EdgeState]:
    """Status of every edge at as_of."""
    retracted = retracted_publishes(retractions)
    return {edge_id: edge_state(edge_id, latest_event(events, edge_id, as_of, retracted), as_of, rules)
            for edge_id in sorted(edge_ids)}


@dataclass(frozen=True)
class HistoryEntry:
    """One event in an edge's history, marked if its publish was retracted."""

    event: Event
    retracted: bool


def history(events: Iterable[Event], retractions: Iterable[Retraction], edge_id: str) -> list[HistoryEntry]:
    """Every event for an edge, oldest first, including retracted ones (shown struck through)."""
    retracted = retracted_publishes(retractions)
    ordered = sorted((e for e in events if e.edge_id == edge_id), key=sort_key)
    return [HistoryEntry(e, e.publish_id in retracted) for e in ordered]
