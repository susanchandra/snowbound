"""The road network: nodes, atomic edges, named features, and path search.

Loaded from JSON shaped like CLAUDE.md section 4. The graph is undirected and unweighted, so
"shortest" means fewest edges.
"""

import json
from collections import deque
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Optional

MAX_PATHS = 50  # safety cap when enumerating equally short paths


@dataclass(frozen=True)
class Edge:
    """An atomic road stretch between two nodes."""

    id: str
    a: str
    b: str
    road: Optional[str] = None
    also_roads: tuple[str, ...] = ()  # a stretch can carry two road numbers (e.g. NH505 and NH3)

    @property
    def roads(self) -> tuple[str, ...]:
        """Every road this edge belongs to."""
        return ((self.road,) if self.road else ()) + self.also_roads

    def on_road(self, road_id: Optional[str]) -> bool:
        """True if the edge carries road_id."""
        return road_id is not None and road_id in self.roads

    def other(self, node: str) -> str:
        """The endpoint that is not `node`."""
        return self.b if node == self.a else self.a


@dataclass(frozen=True)
class Feature:
    """A named place that covers edges (a tunnel, a pass). `node` is set if it also is a point."""

    id: str
    name: str
    edges: tuple[str, ...]
    node: Optional[str] = None


@dataclass
class Network:
    """Nodes, edges, features, the origin node, and an adjacency index."""

    nodes: dict[str, str]  # id -> display name
    edges: dict[str, Edge]
    features: dict[str, Feature]
    origin: str
    adjacency: dict[str, list[tuple[str, str]]] = field(default_factory=dict)  # node -> [(neighbour, edge_id)]

    def incident_edges(self, node: str) -> list[str]:
        """Edge ids touching a node, sorted for determinism."""
        return sorted(edge_id for _, edge_id in self.adjacency.get(node, []))

    def edges_on_road(self, road_id: str) -> list[str]:
        """Edge ids whose road equals road_id, sorted."""
        return sorted(e.id for e in self.edges.values() if e.on_road(road_id))


def _check(condition: bool, message: str) -> None:
    """Raise ValueError with message if condition is false."""
    if not condition:
        raise ValueError(message)


def network_from_dict(data: dict[str, Any]) -> Network:
    """Build and validate a Network. Overlapping edges and dangling references are errors."""
    nodes = {n["id"]: n.get("name", n["id"]) for n in data["nodes"]}
    _check(len(nodes) == len(data["nodes"]), "duplicate node id")
    edges: dict[str, Edge] = {}
    pairs: set[frozenset[str]] = set()
    for raw in data["edges"]:
        edge = Edge(raw["id"], raw["a"], raw["b"], raw.get("road"), tuple(raw.get("also_roads", ())))
        _check(edge.id not in edges, f"duplicate edge id {edge.id}")
        _check(edge.a in nodes and edge.b in nodes, f"edge {edge.id} has an unknown endpoint")
        _check(edge.a != edge.b, f"edge {edge.id} is a loop")
        pair = frozenset((edge.a, edge.b))
        _check(pair not in pairs, f"edge {edge.id} overlaps another edge between the same nodes")
        pairs.add(pair)
        edges[edge.id] = edge
    features: dict[str, Feature] = {}
    for raw in data.get("features", []):
        feature = Feature(raw["id"], raw.get("name", raw["id"]), tuple(raw["edges"]), raw.get("node"))
        _check(feature.id not in nodes and feature.id not in features, f"feature id {feature.id} is not unique")
        _check(all(e in edges for e in feature.edges), f"feature {feature.id} names an unknown edge")
        _check(feature.node is None or feature.node in nodes, f"feature {feature.id} has an unknown node")
        features[feature.id] = feature
    _check(data["origin"] in nodes, "origin is not a node")
    network = Network(nodes, edges, features, data["origin"])
    for edge in edges.values():
        network.adjacency.setdefault(edge.a, []).append((edge.b, edge.id))
        network.adjacency.setdefault(edge.b, []).append((edge.a, edge.id))
    return network


def load_network(path: Path) -> Network:
    """Load and validate a network JSON file."""
    return network_from_dict(json.loads(path.read_text(encoding="utf-8")))


def distances(network: Network, source: str) -> dict[str, int]:
    """Fewest-edges distance from source to every reachable node (BFS)."""
    dist = {source: 0}
    queue = deque([source])
    while queue:
        node = queue.popleft()
        for neighbour, _ in network.adjacency.get(node, []):
            if neighbour not in dist:
                dist[neighbour] = dist[node] + 1
                queue.append(neighbour)
    return dist


def all_shortest_paths(network: Network, source: str, target: str) -> list[tuple[str, ...]]:
    """Every fewest-edges path from source to target, as tuples of edge ids (sorted, capped)."""
    dist_to_target = distances(network, target)
    if source not in dist_to_target:
        return []
    paths: list[tuple[str, ...]] = []

    def walk(node: str, path: tuple[str, ...]) -> None:
        if len(paths) >= MAX_PATHS:
            return
        if node == target:
            paths.append(path)
            return
        for neighbour, edge_id in sorted(network.adjacency[node]):
            if dist_to_target.get(neighbour) == dist_to_target[node] - 1:
                walk(neighbour, path + (edge_id,))

    walk(source, ())
    return paths


def expand_monotone(network: Network, start: str, dist: dict[str, int],
                    first_steps: Optional[set[str]] = None) -> list[str]:
    """Edges reached from start by only moving to nodes with a larger `dist` value.

    Used for "beyond X": with dist measured from the origin this walks away from the origin; with dist
    measured from X it walks away from X. `first_steps` limits which neighbours of start are allowed.
    """
    seen_edges: set[str] = set()
    queue = deque([start])
    visited = {start}
    while queue:
        node = queue.popleft()
        for neighbour, edge_id in network.adjacency.get(node, []):
            if node == start and first_steps is not None and neighbour not in first_steps:
                continue
            if dist.get(neighbour, -1) > dist.get(node, -1):
                seen_edges.add(edge_id)
                if neighbour not in visited:
                    visited.add(neighbour)
                    queue.append(neighbour)
    return sorted(seen_edges)


def walk_road(network: Network, start: str, dist: dict[str, int], roads: set[str],
              first_steps: Optional[set[str]] = None) -> list[str]:
    """Edges from start outward (larger `dist` only), staying on `roads`, stopping at a junction.

    "Beyond X" follows the road through X and ends at the road's end or the next junction (a node
    with three or more edges); the edge into the junction is included, nothing past it. If no edge
    leaving start is on `roads` (or `roads` is empty), the first step may take any outward edge, and
    the walk then follows that edge's roads.
    """
    def outward(node: str, allowed: Optional[set[str]]) -> list[tuple[str, str]]:
        steps = []
        for neighbour, edge_id in network.adjacency.get(node, []):
            if node == start and first_steps is not None and neighbour not in first_steps:
                continue
            if dist.get(neighbour, -1) <= dist.get(node, -1):
                continue
            if allowed is None or set(network.edges[edge_id].roads) & allowed:
                steps.append((neighbour, edge_id))
        return steps

    first = outward(start, roads) if roads else []
    if not first:
        first = outward(start, None)
    seen: set[str] = set()
    queue = deque()
    for neighbour, edge_id in first:
        seen.add(edge_id)
        queue.append((neighbour, set(roads) & set(network.edges[edge_id].roads) or set(network.edges[edge_id].roads)))
    while queue:
        node, allowed = queue.popleft()
        if len(network.adjacency.get(node, [])) >= 3:
            continue  # a junction: the stretch ends here
        for neighbour, edge_id in outward(node, allowed or None):
            if edge_id not in seen:
                seen.add(edge_id)
                queue.append((neighbour, allowed))
    return sorted(seen)
