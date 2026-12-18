"""Map a validated mention to edge claims (CLAUDE.md section 8). Plain rules, no AI.

Flags (on claims or on the resolution):
    UNMAPPED          a name is not in the alias table; nothing is proposed, the operator adds an alias
    ambiguous         several equally short paths and no road to choose; all of them are covered
    open_ended        "beyond"/"upto" coverage runs along the road to its end or next junction; operator checks it
    broad             a whole named road
    inferred          read between the lines (beyond an "upto"); needs operator approval
    point_on_node     a point mention on a plain node; incident edges proposed for review
    feature_endpoint  a feature with no node used as an endpoint; operator picks the edges
    feature_anchor    "beyond" a feature with no node; measured from its far end from the origin
    direction_unresolved  direction_hint present but not understood; fell back to away-from-origin
    road_unmapped     an optional road name is unknown; ignored for path choice
    road_mismatch     a road was named but the chosen path is not on it
    no_path           the two places are not connected
    nothing_beyond    no edges lie beyond the place in that direction
"""

from dataclasses import dataclass, field
from typing import Literal, Optional

from src.extract.schema import Mention
from src.resolve.aliases import AliasTable
from src.resolve.direction import Direction, parse_direction
from src.resolve.network import Network, all_shortest_paths, distances, walk_road

EventStatus = Literal["CLOSED", "RESTRICTED", "NO_CLOSURE_REPORTED"]


@dataclass(frozen=True)
class EdgeClaim:
    """A proposed status for one edge, from one mention."""

    edge_id: str
    status: EventStatus
    restriction: Optional[dict] = None
    time_window: Optional[str] = None
    inferred: bool = False
    flags: tuple[str, ...] = ()


@dataclass(frozen=True)
class Resolution:
    """Everything one mention resolved to."""

    claims: tuple[EdgeClaim, ...] = ()
    unmapped: tuple[str, ...] = ()
    flags: tuple[str, ...] = ()

    @property
    def needs_review(self) -> bool:
        """True if the operator must look at this before it can be published."""
        review = {"UNMAPPED", "ambiguous", "open_ended", "broad", "inferred", "point_on_node",
                  "feature_endpoint", "direction_unresolved", "no_path", "road_mismatch"}
        return bool(review & set(self.flags)) or any(review & set(c.flags) for c in self.claims)


@dataclass
class _Ctx:
    """What every kind-specific resolver needs."""

    mention: Mention
    network: Network
    aliases: AliasTable
    flags: list[str] = field(default_factory=list)


# --- status --------------------------------------------------------------------------------

def event_status(m: Mention) -> EventStatus:
    """Map the stated status to an event status. Never "open": the best is "no closure reported"."""
    has_restriction = m.restriction is not None and not m.restriction.is_empty()
    if m.status == "restricted" or has_restriction or (m.time_window and m.status == "open"):
        return "RESTRICTED"
    if m.status == "closed":
        return "RESTRICTED" if m.time_window else "CLOSED"  # a time-windowed closure is a restriction
    return "NO_CLOSURE_REPORTED"


def _restriction(m: Mention) -> Optional[dict]:
    """The restriction as a plain dict, or None when nothing is set."""
    if m.restriction is None or m.restriction.is_empty():
        return None
    return m.restriction.model_dump()


def _claims(ctx: _Ctx, edge_ids: list[str], status: Optional[EventStatus] = None,
            inferred: bool = False, extra: tuple[str, ...] = ()) -> list[EdgeClaim]:
    """Build claims for edges with the mention's status (or an override) and given flags."""
    m = ctx.mention
    use = status or event_status(m)
    restriction = _restriction(m) if use == "RESTRICTED" else None
    flags = tuple(dict.fromkeys(extra + (("inferred",) if inferred else ())))
    return [EdgeClaim(e, use, restriction, m.time_window, inferred, flags) for e in sorted(set(edge_ids))]


# --- names ---------------------------------------------------------------------------------

def _node_of(ctx: _Ctx, place_id: str) -> Optional[str]:
    """The node for a place id: itself if a node, the feature's node if it has one, else None."""
    if place_id in ctx.network.nodes:
        return place_id
    return ctx.network.features[place_id].node


def _road_filter(ctx: _Ctx) -> Optional[str]:
    """The road id named in the mention, if known; flags unknown road names."""
    if not ctx.mention.road:
        return None
    road = ctx.aliases.road(ctx.mention.road)
    if road is None:
        ctx.flags.append("road_unmapped")
    return road


def _unmapped_names(m: Mention, aliases: AliasTable) -> list[str]:
    """Names in the mention that the alias table does not know."""
    names = [p for p in (m.from_, m.to, m.place) if p]
    missing = [n for n in names if aliases.place(n) is None]
    if m.kind == "road" and aliases.road(m.road) is None:
        missing.append(m.road or "")
    return missing


# --- paths ---------------------------------------------------------------------------------

def _path_edges(ctx: _Ctx, source: str, target: str) -> list[str]:
    """Edges of the shortest path; with ties, choose by road or cover all and flag ambiguous."""
    if source == target:
        return []
    paths = all_shortest_paths(ctx.network, source, target)
    if not paths:
        ctx.flags.append("no_path")
        return []
    road = _road_filter(ctx)
    if len(paths) > 1 and road:
        on_road = [p for p in paths if all(ctx.network.edges[e].on_road(road) for e in p)]
        paths = on_road or paths
    if len(paths) > 1:
        ctx.flags.append("ambiguous")
    elif road and any(not ctx.network.edges[e].on_road(road) for e in paths[0]):
        ctx.flags.append("road_mismatch")
    return sorted({e for p in paths for e in p})


def _arrival_roads(ctx: _Ctx, base: str, anchor: str) -> set[str]:
    """The road(s) the mention is about: the named road, else the road(s) arriving at anchor from base."""
    named = _road_filter(ctx)
    if named:
        return {named}
    net = ctx.network
    roads: set[str] = set()
    for path in all_shortest_paths(net, base, anchor):
        if path:
            roads |= set(net.edges[path[-1]].roads)
    return roads


def _beyond_edges(ctx: _Ctx, anchor: str, direction: Direction) -> list[str]:
    """Edges past anchor in the hinted direction (default: away from origin), along the road through
    anchor, ending at the road's end or the next junction."""
    net = ctx.network
    if direction.mode == "toward" and direction.node is not None:
        target = _node_of(ctx, direction.node)
        if target is not None and target != anchor:
            first_steps = {net.edges[p[0]].other(anchor) for p in all_shortest_paths(net, anchor, target) if p}
            roads = {r for e in net.adjacency.get(anchor, []) if e[0] in first_steps for r in net.edges[e[1]].roads}
            named = _road_filter(ctx)
            return walk_road(net, anchor, distances(net, anchor), {named} if named else roads, first_steps)
    if direction.mode == "away_from" and direction.node is not None:
        source = _node_of(ctx, direction.node)
        if source is not None and source != anchor:
            return walk_road(net, anchor, distances(net, source), _arrival_roads(ctx, source, anchor))
    if direction.hint_present:
        ctx.flags.append("direction_unresolved")
    return walk_road(net, anchor, distances(net, net.origin), _arrival_roads(ctx, net.origin, anchor))


def _anchor(ctx: _Ctx, place_id: str) -> Optional[str]:
    """Node to measure "beyond"/"upto" from. Node-less features use their end farthest from origin."""
    node = _node_of(ctx, place_id)
    if node is not None:
        return node
    feature = ctx.network.features[place_id]
    dist = distances(ctx.network, ctx.network.origin)
    ends = {n for e in feature.edges for n in (ctx.network.edges[e].a, ctx.network.edges[e].b)}
    ctx.flags.append("feature_anchor")
    return max(sorted(ends), key=lambda n: dist.get(n, -1))


# --- kinds ---------------------------------------------------------------------------------

def _span(ctx: _Ctx) -> list[EdgeClaim]:
    """span(from, to) -> all edges on the shortest path."""
    a = _node_of(ctx, ctx.aliases.place(ctx.mention.from_))
    b = _node_of(ctx, ctx.aliases.place(ctx.mention.to))
    if a is None or b is None:
        ctx.flags.append("feature_endpoint")
        return []
    return _claims(ctx, _path_edges(ctx, a, b))


def _point(ctx: _Ctx) -> list[EdgeClaim]:
    """point(place) -> a feature's edges; a plain node -> its incident edges, for review."""
    place_id = ctx.aliases.place(ctx.mention.place)
    if place_id in ctx.network.features:
        return _claims(ctx, list(ctx.network.features[place_id].edges))
    return _claims(ctx, ctx.network.incident_edges(place_id), extra=("point_on_node",))


def _beyond(ctx: _Ctx) -> list[EdgeClaim]:
    """beyond(place) -> edges past it along its road, to the road's end or next junction, open_ended."""
    anchor = _anchor(ctx, ctx.aliases.place(ctx.mention.place))
    direction = parse_direction(ctx.mention.direction_hint, ctx.aliases)
    edges = _beyond_edges(ctx, anchor, direction)
    if not edges:
        ctx.flags.append("nothing_beyond")
    return _claims(ctx, edges, extra=("open_ended",))


def _upto_base(ctx: _Ctx) -> str:
    """Where an "upto" is measured from: the origin, or X in "from X side"."""
    direction = parse_direction(ctx.mention.direction_hint, ctx.aliases)
    if direction.mode == "away_from" and direction.node is not None:
        node = _node_of(ctx, direction.node)
        if node is not None:
            return node
    if direction.hint_present:
        ctx.flags.append("direction_unresolved")
    return ctx.network.origin


def _upto(ctx: _Ctx) -> list[EdgeClaim]:
    """upto(place): stated claim base..place; if passable, inferred closure beyond place."""
    place_id = ctx.aliases.place(ctx.mention.place)
    anchor = _anchor(ctx, place_id)
    base = _upto_base(ctx)
    stated_edges = _path_edges(ctx, base, anchor)
    if place_id in ctx.network.features:  # "up to the tunnel" includes the tunnel itself
        stated_edges = sorted(set(stated_edges) | set(ctx.network.features[place_id].edges))
    claims = _claims(ctx, stated_edges)
    if event_status(ctx.mention) in ("NO_CLOSURE_REPORTED", "RESTRICTED"):
        beyond = [e for e in walk_road(ctx.network, anchor, distances(ctx.network, base),
                                       _arrival_roads(ctx, base, anchor)) if e not in stated_edges]
        claims += _claims(ctx, beyond, status="CLOSED", inferred=True, extra=("open_ended",))
    return claims


def _road(ctx: _Ctx) -> list[EdgeClaim]:
    """road(name) -> every edge on that road, flagged broad."""
    return _claims(ctx, ctx.network.edges_on_road(ctx.aliases.road(ctx.mention.road)), extra=("broad",))


_KINDS = {"span": _span, "point": _point, "beyond": _beyond, "upto": _upto, "road": _road}


def resolve_mention(m: Mention, network: Network, aliases: AliasTable) -> Resolution:
    """Resolve one validated mention. Unknown names stop resolution: nothing is guessed."""
    missing = _unmapped_names(m, aliases)
    if missing:
        return Resolution(unmapped=tuple(missing), flags=("UNMAPPED",))
    ctx = _Ctx(m, network, aliases)
    claims = _KINDS[m.kind](ctx)
    return Resolution(tuple(claims), (), tuple(dict.fromkeys(ctx.flags)))
