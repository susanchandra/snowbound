"""Events: the append-only log that every status is computed from (CLAUDE.md section 8)."""

import hashlib
from dataclasses import dataclass
from datetime import datetime
from typing import Optional

from src.common.models import SourceType
from src.extract.schema import Mention
from src.resolve.resolve import EdgeClaim, EventStatus, Resolution
from src.state.staleness import DurationClass, duration_class
from src.state.timeparse import resolve_time


@dataclass(frozen=True)
class Event:
    """One status claim for one edge, from one approved publish."""

    event_id: str
    edge_id: str
    status: EventStatus
    restriction: Optional[dict]
    time_window: Optional[str]
    duration_class: DurationClass
    reported_at: datetime
    recorded_at: datetime  # when the operator published it into Snowbound
    advisory_id: str
    source_type: SourceType
    evidence: str
    inferred: bool
    flags: tuple[str, ...]
    publish_id: str
    time_rule: str
    effective_from: Optional[datetime] = None  # display only, never used for ordering
    publisher: str = ""
    method: str = ""  # "model:<id>" or "manual" / "manual (prepared from human labels)"; shown in history


@dataclass(frozen=True)
class Retraction:
    """Withdraws every event of one publish. It is an event too: nothing is deleted."""

    publish_id: str
    recorded_at: datetime
    reason: str


def make_event_id(publish_id: str, claim: EdgeClaim, evidence: str) -> str:
    """Deterministic id: the same publish of the same claim always gets the same id."""
    raw = "|".join([publish_id, claim.edge_id, claim.status, str(claim.inferred), evidence])
    return hashlib.sha256(raw.encode("utf-8")).hexdigest()[:16]


def events_from_resolution(resolution: Resolution, mention: Mention, *, advisory_id: str,
                           source_type: SourceType, published_at: datetime, publish_id: str,
                           recorded_at: datetime, publisher: str = "",
                           mention_flags: tuple[str, ...] = (), method: str = "") -> list[Event]:
    """Turn one mention's approved claims into events. mention_flags are validation flags (multi_claim)."""
    when = resolve_time(mention.time_text, published_at)
    duration = duration_class(mention.duration_text)
    return [
        Event(
            event_id=make_event_id(publish_id, claim, mention.evidence),
            edge_id=claim.edge_id,
            status=claim.status,
            restriction=claim.restriction,
            time_window=claim.time_window,
            duration_class=duration,
            reported_at=when.reported_at,
            recorded_at=recorded_at,
            advisory_id=advisory_id,
            source_type=source_type,
            evidence=mention.evidence,
            inferred=claim.inferred,
            flags=tuple(dict.fromkeys(claim.flags + resolution.flags + mention_flags)),
            publish_id=publish_id,
            time_rule=when.rule,
            effective_from=when.effective_from,
            publisher=publisher,
            method=method,
        )
        for claim in resolution.claims
    ]
