"""Operator and guest operations on top of a Store. Pure apart from the store and the model call.

Flow (CLAUDE.md section 10):
  draft(advisory)        -> extract (cached), validate, resolve; saved as a draft publish
  review(publish_id)     -> per mention: evidence, flags, claims with current -> proposed per edge
  add_alias(...)         -> learned alias stored; the draft is re-resolved (the model is NOT re-asked)
  approve(publish_id, claim_ids) -> events written under that publish_id
  retract(publish_id)    -> a retraction event; nothing is deleted
  guest_rows(as_of)      -> status line per edge, corridor order, wording only from display.py
"""

import hashlib
from datetime import datetime, timezone
from typing import Any, Callable, Iterable, Optional

from src.common.models import Advisory
from src.extract.schema import Mention
from src.resolve.aliases import AliasTable, LearnedAlias, build_alias_table
from src.resolve.network import Network
from src.api.manual import ManualEntryError, build_manual
from src.resolve.resolve import EdgeClaim, Resolution, resolve_mention
from src.state.display import describe, fmt_time, headline
from src.state.events import Event, Retraction, events_from_resolution
from src.state.fold import history, state_at
from src.state.staleness import StalenessRules

Extractor = Callable[[Advisory], dict[str, Any]]  # returns run_to_json(...) output
ROAD_ORDER = ("NH3", "ROHTANG_ROAD", "NH505", "DS", "SKTT")
REVIEW_FLAGS = {"inferred", "open_ended", "ambiguous", "broad", "multi_claim", "UNMAPPED", "point_on_node",
                "feature_endpoint", "direction_unresolved", "no_path", "road_mismatch", "conflicting_duplicate"}


def now_utc() -> datetime:
    return datetime.now(timezone.utc)


def corridor_order(network: Network) -> list[str]:
    """Edge ids grouped by road in corridor order, then by hops from the origin."""
    from collections import deque
    dist = {network.origin: 0}
    queue = deque([network.origin])
    while queue:
        n = queue.popleft()
        for m, _ in network.adjacency.get(n, []):
            if m not in dist:
                dist[m] = dist[n] + 1
                queue.append(m)
    def key(edge_id: str) -> tuple:
        e = network.edges[edge_id]
        rank = ROAD_ORDER.index(e.road) if e.road in ROAD_ORDER else len(ROAD_ORDER)
        return (rank, min(dist.get(e.a, 99), dist.get(e.b, 99)), edge_id)
    return sorted(network.edges, key=key)


def edge_label(network: Network, edge_id: str) -> str:
    e = network.edges[edge_id]
    return f"{network.nodes[e.a]} – {network.nodes[e.b]}"


def claim_key(e: Event) -> tuple:
    """What makes two events the same claim, whichever publish carried them (for idempotent publish)."""
    import json
    return (e.advisory_id, e.edge_id, e.status, json.dumps(e.restriction, sort_keys=True), e.time_window,
            e.reported_at.isoformat(), e.evidence, e.inferred)


SMOKE_PREFIX = "smoke_"  # advisories for the live smoke test: their events never reach guest views


def is_test_event(e: Event) -> bool:
    """Events of smoke-test advisories live under a separate key and are folded only on request."""
    return e.advisory_id.startswith(SMOKE_PREFIX)


def publish_method(publish: dict[str, Any]) -> str:
    """How a publish's claims were made: manual, or model:<model id>."""
    return publish.get("method") or f"model:{publish['run'].get('model') or 'unknown'}"


def make_publish_id(advisory_id: str, created_at: datetime) -> str:
    return "pub_" + hashlib.sha256(f"{advisory_id}|{created_at.isoformat()}".encode()).hexdigest()[:12]


class Service:
    def __init__(self, store: Any, network: Network, alias_data: dict[str, Any], rules: StalenessRules,
                 extractor: Optional[Extractor] = None, clock: Callable[[], datetime] = now_utc) -> None:
        self.store, self.network, self.alias_data, self.rules = store, network, alias_data, rules
        self.extractor, self.clock = extractor, clock
        self.order = corridor_order(network)

    # --- shared -----------------------------------------------------------------------------

    def aliases(self) -> AliasTable:
        return build_alias_table(self.network, self.alias_data, self.store.aliases())

    def events(self, test: bool = False) -> list[Event]:
        """The event log; smoke-test events are a separate set, never mixed into guest views."""
        return [e for e in self.store.events() if is_test_event(e) == test]

    def current(self, as_of: Optional[datetime] = None, test: bool = False) -> dict[str, Any]:
        return state_at(self.events(test), self.store.retractions(), self.network.edges,
                        as_of or self.clock(), self.rules)

    # --- operator ---------------------------------------------------------------------------

    def draft(self, advisory: Advisory, run: Optional[dict[str, Any]] = None) -> dict[str, Any]:
        """Extract (unless a run is given, e.g. a cached one), store the advisory and a draft publish."""
        if run is None:
            if self.extractor is None:
                raise ValueError("no extractor configured")
            run = self.extractor(advisory)
        created = self.clock()
        advisory_dict = advisory.model_dump(mode="json")
        self.store.put_advisory(advisory_dict)
        publish = {"publish_id": make_publish_id(advisory.id, created), "advisory_id": advisory.id,
                   "advisory": advisory_dict, "run": run, "status": "draft", "created_at": created.isoformat()}
        self.store.put_publish(publish)
        return publish

    def draft_manual(self, advisory: Advisory, entries: list[dict[str, Any]],
                     method: str = "manual") -> dict[str, Any]:
        """Tier 1: a draft publish from hand-entered claims, checked like model mentions. No model call.

        Raises ManualEntryError (a ValueError) naming the entry and the failed check.
        """
        if not entries:
            raise ManualEntryError("add at least one entry")
        items, aliases = [], self.aliases()
        for n, entry in enumerate(entries, 1):
            try:
                claim = build_manual(entry, advisory.raw_text, self.network, aliases)
            except ManualEntryError as e:
                raise ManualEntryError(f"entry {n}: {e}") from e
            v = claim.validated
            items.append({"flags": list(v.flags), "highlights": [list(h) for h in v.highlights],
                          **v.mention.model_dump(by_alias=True),
                          "manual": {"edge_ids": list(claim.edge_ids), "status": claim.status,
                                     "restriction": claim.restriction, "time_window": claim.time_window}})
        created = self.clock()
        advisory_dict = advisory.model_dump(mode="json")
        self.store.put_advisory(advisory_dict)
        publish = {"publish_id": make_publish_id(advisory.id, created), "advisory_id": advisory.id,
                   "advisory": advisory_dict, "method": method, "status": "draft", "created_at": created.isoformat(),
                   "run": {"model": None, "accepted": items, "rejected": []}}
        self.store.put_publish(publish)
        return publish

    def _resolved(self, publish: dict[str, Any]) -> list[tuple[dict[str, Any], Mention, Resolution]]:
        aliases = self.aliases()
        out = []
        for item in publish["run"]["accepted"]:
            fields = {k: v for k, v in item.items() if k not in ("flags", "highlights", "manual")}
            mention = Mention.model_validate(fields)
            manual = item.get("manual")
            if manual:  # the operator chose the stretches: no resolver, no inference
                res = Resolution(tuple(EdgeClaim(e, manual["status"], manual["restriction"], manual["time_window"])
                                       for e in manual["edge_ids"]))
            else:
                res = resolve_mention(mention, self.network, aliases)
            out.append((item, mention, res))
        return out

    def review(self, publish_id: str) -> dict[str, Any]:
        """Everything the diff review needs. Default approval: stated claims that need no review."""
        publish = self._require(publish_id)
        state = self.current()
        mentions, unmapped = [], set()
        for i, (item, mention, res) in enumerate(self._resolved(publish)):
            unmapped |= set(res.unmapped)
            claims = []
            advisory = Advisory.model_validate(publish["advisory"])
            preview = {(e.edge_id, e.inferred): e for e in events_from_resolution(
                res, mention, advisory_id=advisory.id, source_type=advisory.source_type,
                published_at=advisory.published_at, publish_id=publish_id, recorded_at=self.clock(),
                publisher=advisory.publisher, mention_flags=tuple(item["flags"]), method=publish_method(publish))}
            for c in res.claims:
                cur = state[c.edge_id]
                proposed = preview[(c.edge_id, c.inferred)]
                flags = sorted(proposed.flags)
                claims.append({
                    "claim_id": f"{i}:{c.edge_id}:{int(c.inferred)}", "edge_id": c.edge_id,
                    "edge": edge_label(self.network, c.edge_id), "from_status": cur.status, "to_status": c.status,
                    "current": describe(cur), "proposed": headline(proposed), "inferred": c.inferred,
                    "flags": flags, "default_approved": not c.inferred and not (set(flags) & {"inferred", "ambiguous", "broad"}),
                })
            claims.sort(key=lambda c: self.order.index(c["edge_id"]))
            mentions.append({"index": i, "kind": mention.kind, "status": mention.status, "evidence": mention.evidence,
                             "highlights": item["highlights"], "flags": sorted(set(item["flags"]) | set(res.flags)),
                             "unmapped": list(res.unmapped), "claims": claims})
        return {"publish_id": publish_id, "status": publish["status"], "advisory": publish["advisory"],
                "mentions": mentions, "unmapped": sorted(unmapped),
                "rejected": publish["run"]["rejected"], "model": publish["run"].get("model"),
                "method": publish_method(publish),
                "places": sorted(set(self.network.nodes) | set(self.network.features))}

    def add_alias(self, spelling: str, target_id: str, added_by: str = "operator") -> None:
        if target_id not in self.network.nodes and target_id not in self.network.features:
            raise ValueError(f"unknown place id {target_id}")
        self.store.add_alias(LearnedAlias(spelling, target_id, added_by, self.clock().isoformat()))

    def approve(self, publish_id: str, claim_ids: Iterable[str]) -> list[Event]:
        publish = self._require(publish_id)
        if publish["status"] != "draft":
            raise ValueError(f"publish {publish_id} is {publish['status']}")
        wanted, recorded = set(claim_ids), self.clock()
        advisory = Advisory.model_validate(publish["advisory"])
        events: list[Event] = []
        for i, (item, mention, res) in enumerate(self._resolved(publish)):
            keep = tuple(c for c in res.claims if f"{i}:{c.edge_id}:{int(c.inferred)}" in wanted)
            if keep:
                events += events_from_resolution(
                    Resolution(keep, res.unmapped, res.flags), mention, advisory_id=advisory.id,
                    source_type=advisory.source_type, published_at=advisory.published_at, publish_id=publish_id,
                    recorded_at=recorded, publisher=advisory.publisher, mention_flags=tuple(item["flags"]),
                    method=publish_method(publish))
        # Idempotent: a claim already live from an earlier publish of the same advisory is not written again
        # (same advisory approved twice = no duplicate events). Claims from retracted publishes don't count.
        retracted = {r.publish_id for r in self.store.retractions()}
        live = {claim_key(e) for e in self.store.events() if e.publish_id not in retracted}
        new_events = [e for e in events if claim_key(e) not in live]
        self.store.add_events(new_events)
        self.store.put_publish({**publish, "status": "published", "published_at": recorded.isoformat(),
                                "event_count": len(new_events), "duplicates_skipped": len(events) - len(new_events)})
        return new_events

    def retract(self, publish_id: str, reason: str) -> Retraction:
        publish = self._require(publish_id)
        if publish["status"] != "published":
            raise ValueError(f"only a published publish can be retracted (this one is {publish['status']})")
        r = Retraction(publish_id, self.clock(), reason or "retracted by operator")
        self.store.add_retraction(r)
        self.store.put_publish({**publish, "status": "retracted", "retracted_at": r.recorded_at.isoformat()})
        return r

    def publishes(self) -> list[dict[str, Any]]:
        rows = [{k: p.get(k) for k in ("publish_id", "advisory_id", "status", "method", "created_at", "published_at", "event_count")}
                for p in self.store.list_publishes()]
        return sorted(rows, key=lambda r: r["created_at"] or "", reverse=True)

    def _require(self, publish_id: str) -> dict[str, Any]:
        p = self.store.get_publish(publish_id)
        if p is None:
            raise KeyError(publish_id)
        return p

    # --- guest ------------------------------------------------------------------------------

    def guest_rows(self, as_of: Optional[datetime] = None, test: bool = False) -> list[dict[str, Any]]:
        state = self.current(as_of, test)
        rows = []
        for edge_id in self.order:
            s, e = state[edge_id], self.network.edges[edge_id]
            rows.append({"edge_id": edge_id, "edge": edge_label(self.network, edge_id), "road": e.road,
                         "status": s.status, "stale": s.stale, "line": describe(s),
                         "evidence": s.event.evidence if s.event else None,
                         "inferred": bool(s.event and s.event.inferred)})
        return rows

    def edge_history(self, edge_id: str, test: bool = False) -> list[dict[str, Any]]:
        if edge_id not in self.network.edges:
            raise KeyError(edge_id)
        return [{"when": fmt_time(h.event.reported_at), "status": h.event.status, "line": headline(h.event),
                 "evidence": h.event.evidence, "publisher": h.event.publisher, "advisory_id": h.event.advisory_id,
                 "inferred": h.event.inferred, "retracted": h.retracted, "method": h.event.method}
                for h in reversed(history(self.events(test), self.store.retractions(), edge_id))]

    def time_range(self) -> Optional[tuple[str, str]]:
        events = self.events()  # live events only: smoke-test events never shape the guest slider
        if not events:
            return None
        return (min(e.reported_at for e in events).isoformat(), self.clock().isoformat())
