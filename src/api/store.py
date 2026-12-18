"""Persistence: an append-only event log plus advisories, publishes (drafts) and learned aliases.

Two implementations with the same methods:
- LocalStore: JSON files in a folder (tests, local runs, the seed script).
- DynamoStore: four DynamoDB tables (deployed). Each item keeps its payload as one JSON string, so
  no float/Decimal conversion is needed and the item shape never drifts from the local store.

Events and retractions are only ever added, never edited or deleted.
"""

import json
from dataclasses import asdict
from datetime import datetime
from pathlib import Path
from typing import Any, Iterable, Optional, Protocol

from src.resolve.aliases import LearnedAlias
from src.state.events import Event, Retraction

_DT_FIELDS = ("reported_at", "recorded_at", "effective_from")


def event_to_dict(e: Event) -> dict[str, Any]:
    d = asdict(e)
    for k in _DT_FIELDS:
        d[k] = d[k].isoformat() if d[k] else None
    d["flags"] = list(e.flags)
    return d


def event_from_dict(d: dict[str, Any]) -> Event:
    d = dict(d)
    for k in _DT_FIELDS:
        d[k] = datetime.fromisoformat(d[k]) if d.get(k) else None
    d["flags"] = tuple(d["flags"])
    return Event(**d)


def retraction_to_dict(r: Retraction) -> dict[str, Any]:
    return {"publish_id": r.publish_id, "recorded_at": r.recorded_at.isoformat(), "reason": r.reason}


def retraction_from_dict(d: dict[str, Any]) -> Retraction:
    return Retraction(d["publish_id"], datetime.fromisoformat(d["recorded_at"]), d["reason"])


class Store(Protocol):
    def put_advisory(self, advisory: dict[str, Any]) -> None: ...
    def get_advisory(self, advisory_id: str) -> Optional[dict[str, Any]]: ...
    def put_publish(self, publish: dict[str, Any]) -> None: ...
    def get_publish(self, publish_id: str) -> Optional[dict[str, Any]]: ...
    def list_publishes(self) -> list[dict[str, Any]]: ...
    def add_events(self, events: Iterable[Event]) -> None: ...
    def events(self) -> list[Event]: ...
    def add_retraction(self, retraction: Retraction) -> None: ...
    def retractions(self) -> list[Retraction]: ...
    def add_alias(self, alias: LearnedAlias) -> None: ...
    def aliases(self) -> list[LearnedAlias]: ...


class LocalStore:
    """JSON-lines files in one folder."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        folder.mkdir(parents=True, exist_ok=True)

    def _read(self, name: str) -> list[dict[str, Any]]:
        path = self.folder / f"{name}.jsonl"
        if not path.exists():
            return []
        return [json.loads(l) for l in path.read_text(encoding="utf-8").splitlines() if l.strip()]

    def _append(self, name: str, rows: Iterable[dict[str, Any]]) -> None:
        with (self.folder / f"{name}.jsonl").open("a", encoding="utf-8") as f:
            for row in rows:
                f.write(json.dumps(row, ensure_ascii=False) + "\n")

    def _latest(self, name: str, key: str) -> dict[str, dict[str, Any]]:
        """Records that may be rewritten (advisories, publishes): the last line per key wins."""
        out: dict[str, dict[str, Any]] = {}
        for row in self._read(name):
            out[row[key]] = row
        return out

    def put_advisory(self, advisory: dict[str, Any]) -> None:
        self._append("advisories", [advisory])

    def get_advisory(self, advisory_id: str) -> Optional[dict[str, Any]]:
        return self._latest("advisories", "id").get(advisory_id)

    def put_publish(self, publish: dict[str, Any]) -> None:
        self._append("publishes", [publish])

    def get_publish(self, publish_id: str) -> Optional[dict[str, Any]]:
        return self._latest("publishes", "publish_id").get(publish_id)

    def list_publishes(self) -> list[dict[str, Any]]:
        return list(self._latest("publishes", "publish_id").values())

    def add_events(self, events: Iterable[Event]) -> None:
        self._append("events", (event_to_dict(e) for e in events))

    def events(self) -> list[Event]:
        return [event_from_dict(d) for d in self._read("events")]

    def add_retraction(self, retraction: Retraction) -> None:
        self._append("retractions", [retraction_to_dict(retraction)])

    def retractions(self) -> list[Retraction]:
        return [retraction_from_dict(d) for d in self._read("retractions")]

    def add_alias(self, alias: LearnedAlias) -> None:
        self._append("aliases", [asdict(alias)])

    def aliases(self) -> list[LearnedAlias]:
        return [LearnedAlias(**d) for d in self._read("aliases")]


class DynamoStore:
    """Four on-demand tables. Table names come from the Lambda environment."""

    def __init__(self, advisories: str, events: str, publishes: str, aliases: str, client: Any = None) -> None:
        import boto3  # only needed when deployed
        self.db = client or boto3.client("dynamodb")
        self.t = {"advisories": advisories, "events": events, "publishes": publishes, "aliases": aliases}

    def _put(self, table: str, keys: dict[str, str], payload: dict[str, Any]) -> None:
        item = {k: {"S": v} for k, v in keys.items()}
        item["data"] = {"S": json.dumps(payload, ensure_ascii=False)}
        self.db.put_item(TableName=self.t[table], Item=item)

    def _get(self, table: str, keys: dict[str, str]) -> Optional[dict[str, Any]]:
        res = self.db.get_item(TableName=self.t[table], Key={k: {"S": v} for k, v in keys.items()},
                               ConsistentRead=True)
        return json.loads(res["Item"]["data"]["S"]) if "Item" in res else None

    def _scan(self, table: str) -> list[dict[str, Any]]:
        out, kwargs = [], {"TableName": self.t[table], "ConsistentRead": True}
        while True:
            res = self.db.scan(**kwargs)
            out += [json.loads(i["data"]["S"]) for i in res.get("Items", [])]
            if "LastEvaluatedKey" not in res:
                return out
            kwargs["ExclusiveStartKey"] = res["LastEvaluatedKey"]

    def put_advisory(self, advisory: dict[str, Any]) -> None:
        self._put("advisories", {"id": advisory["id"]}, advisory)

    def get_advisory(self, advisory_id: str) -> Optional[dict[str, Any]]:
        return self._get("advisories", {"id": advisory_id})

    def put_publish(self, publish: dict[str, Any]) -> None:
        self._put("publishes", {"publish_id": publish["publish_id"]}, publish)

    def get_publish(self, publish_id: str) -> Optional[dict[str, Any]]:
        return self._get("publishes", {"publish_id": publish_id})

    def list_publishes(self) -> list[dict[str, Any]]:
        return [p for p in self._scan("publishes") if "publish_id" in p]

    def add_events(self, events: Iterable[Event]) -> None:
        for e in events:
            sk = f"{e.reported_at.isoformat()}#{e.event_id}"
            self.db.put_item(TableName=self.t["events"],
                             Item={"edge_id": {"S": e.edge_id}, "sk": {"S": sk},
                                   "data": {"S": json.dumps(event_to_dict(e), ensure_ascii=False)}},
                             ConditionExpression="attribute_not_exists(sk)")  # append-only

    def events(self) -> list[Event]:
        return [event_from_dict(d) for d in self._scan("events")]

    def add_retraction(self, retraction: Retraction) -> None:
        # Retractions live in the publishes table under their own key, never overwriting the publish.
        self._put("publishes", {"publish_id": f"retraction#{retraction.publish_id}#{retraction.recorded_at.isoformat()}"},
                  {"retraction": retraction_to_dict(retraction)})

    def retractions(self) -> list[Retraction]:
        return [retraction_from_dict(d["retraction"]) for d in self._scan("publishes") if "retraction" in d]

    def add_alias(self, alias: LearnedAlias) -> None:
        self._put("aliases", {"spelling": alias.spelling}, asdict(alias))

    def aliases(self) -> list[LearnedAlias]:
        return [LearnedAlias(**d) for d in self._scan("aliases")]
