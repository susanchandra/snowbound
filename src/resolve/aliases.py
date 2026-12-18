"""Name lookup: spellings as written in advisories -> node/feature IDs and road IDs.

aliases.json shape:
    {"places": {"<spelling>": "<NODE_OR_FEATURE_ID>", ...},
     "roads":  {"<spelling>": "<ROAD_ID>", ...}}

Lookup is case-, space-, hyphen- and punctuation-insensitive (see name_key). It is not
script-insensitive by conversion: a Devanagari spelling must be listed as its own alias.
Every node name, feature name, node/feature ID and road ID is an alias of itself automatically.
"""

import json
from dataclasses import dataclass
from pathlib import Path
from typing import Any, Iterable, Optional

from src.common.normalise import name_key
from src.resolve.network import Network


@dataclass(frozen=True)
class LearnedAlias:
    """An alias an operator added during review (stored in DynamoDB later)."""

    spelling: str
    target_id: str
    added_by: str
    added_at: str  # ISO timestamp


@dataclass
class AliasTable:
    """Normalised spelling -> ID, for places and roads."""

    places: dict[str, str]
    roads: dict[str, str]

    def place(self, spelling: Optional[str]) -> Optional[str]:
        """Node/feature ID for a spelling, or None if unknown."""
        return self.places.get(name_key(spelling)) if spelling else None

    def road(self, spelling: Optional[str]) -> Optional[str]:
        """Road ID for a spelling, or None if unknown."""
        return self.roads.get(name_key(spelling)) if spelling else None


def _add(table: dict[str, str], spelling: str, target: str) -> None:
    """Add one alias; the same normalised spelling pointing at two IDs is an error."""
    key = name_key(spelling)
    if not key:
        raise ValueError(f"alias {spelling!r} has no letters or digits")
    existing = table.get(key)
    if existing is not None and existing != target:
        raise ValueError(f"alias {spelling!r} points at both {existing} and {target}")
    table[key] = target


def build_alias_table(network: Network, data: dict[str, Any],
                      learned: Iterable[LearnedAlias] = ()) -> AliasTable:
    """Combine built-in names, aliases.json data and operator-learned aliases."""
    places: dict[str, str] = {}
    roads: dict[str, str] = {}
    for node_id, name in network.nodes.items():
        _add(places, node_id, node_id)
        _add(places, name, node_id)
    for feature in network.features.values():
        _add(places, feature.id, feature.id)
        _add(places, feature.name, feature.id)
    for road_id in {r for e in network.edges.values() for r in e.roads}:
        _add(roads, road_id, road_id)
    known = set(network.nodes) | set(network.features)
    for spelling, target in data.get("places", {}).items():
        if target not in known:
            raise ValueError(f"alias {spelling!r} points at unknown place {target}")
        _add(places, spelling, target)
    known_roads = set(roads.values())
    for spelling, target in data.get("roads", {}).items():
        if target not in known_roads:
            raise ValueError(f"road alias {spelling!r} points at unknown road {target}")
        _add(roads, spelling, target)
    for alias in learned:
        if alias.target_id not in known:
            raise ValueError(f"learned alias {alias.spelling!r} points at unknown place {alias.target_id}")
        _add(places, alias.spelling, alias.target_id)
    return AliasTable(places, roads)


def load_alias_table(network: Network, path: Path, learned: Iterable[LearnedAlias] = ()) -> AliasTable:
    """Load aliases.json and build the table."""
    return build_alias_table(network, json.loads(path.read_text(encoding="utf-8")), learned)
