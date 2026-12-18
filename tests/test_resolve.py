"""Resolver tests on the synthetic graph in conftest.py (fictional places only)."""

import pytest

from src.extract.schema import Mention
from src.resolve.aliases import LearnedAlias, build_alias_table
from src.resolve.direction import parse_direction
from src.resolve.network import all_shortest_paths, network_from_dict
from src.resolve.resolve import event_status, resolve_mention

EV = "SYNTHETIC evidence sentence."


def m(**kw) -> Mention:
    """A mention with defaults for fields a test doesn't care about."""
    base = {"kind": "point", "status": "closed", "evidence": EV}
    base.update(kw)
    return Mention.model_validate(base)


def edges(resolution, inferred=None) -> list[str]:
    """Edge ids of the claims, optionally only (non-)inferred ones."""
    return sorted(c.edge_id for c in resolution.claims if inferred is None or c.inferred == inferred)


# --- network loading -----------------------------------------------------------------------

def test_overlapping_edges_are_rejected(network_data):
    network_data["edges"].append({"id": "A__O", "a": "A", "b": "O", "road": "R1"})
    with pytest.raises(ValueError, match="overlaps"):
        network_from_dict(network_data)


@pytest.mark.parametrize("change, message", [
    (lambda d: d["edges"].append({"id": "Z", "a": "O", "b": "NOPE"}), "unknown endpoint"),
    (lambda d: d["features"].append({"id": "F2", "edges": ["NOPE"]}), "unknown edge"),
    (lambda d: d.update(origin="NOPE"), "origin"),
])
def test_dangling_references_are_rejected(network_data, change, message):
    change(network_data)
    with pytest.raises(ValueError, match=message):
        network_from_dict(network_data)


def test_shortest_paths_unique_and_tied(network):
    assert all_shortest_paths(network, "O", "C") == [("O__A", "A__B", "B__C")]
    assert len(all_shortest_paths(network, "D", "H")) == 2


# --- aliases -------------------------------------------------------------------------------

@pytest.mark.parametrize("spelling", ["Origin", "origin", "ORIGIN TOWN", "Origin-Town", " origin  town. ", "ओरिजिन", "O"])
def test_alias_lookup_is_case_space_punctuation_insensitive(aliases, spelling):
    assert aliases.place(spelling) == "O"


def test_unknown_and_transliterated_names_are_not_guessed(aliases):
    assert aliases.place("Origen") is None
    assert aliases.place("चारली") is None  # only the listed Devanagari spelling works


def test_road_aliases(aliases):
    assert aliases.road("road one") == aliases.road("R 1") == aliases.road("r1") == "R1"


def test_conflicting_alias_is_an_error(network):
    with pytest.raises(ValueError, match="both"):
        build_alias_table(network, {"places": {"Alpha": "B"}})


def test_learned_alias_is_used(network):
    learned = [LearnedAlias("Alfaa", "A", "operator", "2000-01-01T00:00:00+05:30")]
    assert build_alias_table(network, {}, learned).place("alfaa") == "A"


# --- direction hints -----------------------------------------------------------------------

@pytest.mark.parametrize("hint, mode, node", [
    ("towards Bravo", "toward", "B"), ("toward the Bee side", "toward", "B"),
    ("Bravo ki taraf", "toward", "B"), ("चार्ली की ओर", "toward", "C"),
    ("from Origin side", "away_from", "O"), ("Bravo ki taraf se", "away_from", "B"),
    ("चार्ली की तरफ से", "away_from", "C"),
])
def test_direction_phrases(aliases, hint, mode, node):
    d = parse_direction(hint, aliases)
    assert (d.mode, d.node) == (mode, node)


@pytest.mark.parametrize("hint", ["near the river", "towards Nowhere", "Bravo se"])
def test_unknown_direction_is_unresolved(aliases, hint):
    d = parse_direction(hint, aliases)
    assert d.mode is None and d.hint_present


# --- status mapping ------------------------------------------------------------------------

@pytest.mark.parametrize("fields, expected", [
    ({"status": "closed"}, "CLOSED"),
    ({"status": "restricted"}, "RESTRICTED"),
    ({"status": "open"}, "NO_CLOSURE_REPORTED"),
    ({"status": "open", "restriction": {"vehicle": "4x4"}}, "RESTRICTED"),
    ({"status": "open", "restriction": {"vehicle": None, "one_way": None, "other": None}}, "NO_CLOSURE_REPORTED"),
    ({"status": "open", "time_window": "10 AM to 2 PM"}, "RESTRICTED"),
    ({"status": "closed", "time_window": "10 AM to 2 PM"}, "RESTRICTED"),
])
def test_event_status(fields, expected):
    assert event_status(m(place="Alpha", **fields)) == expected


# --- span ----------------------------------------------------------------------------------

def test_span_covers_the_shortest_path(network, aliases):
    r = resolve_mention(m(kind="span", **{"from": "origin"}, to="Charly"), network, aliases)
    assert edges(r) == ["A__B", "B__C", "O__A"] and r.flags == ()
    assert all(c.status == "CLOSED" for c in r.claims)


def test_span_with_tied_paths_is_ambiguous_and_covers_all(network, aliases):
    r = resolve_mention(m(kind="span", **{"from": "Delta"}, to="Hotel"), network, aliases)
    assert edges(r) == ["D__F", "D__G", "F__H", "G__H"] and "ambiguous" in r.flags


def test_span_tie_broken_by_road(network, aliases):
    r = resolve_mention(m(kind="span", **{"from": "Delta"}, to="Hotel", road="Road One"), network, aliases)
    assert edges(r) == ["D__F", "F__H"] and "ambiguous" not in r.flags


def test_span_with_unknown_road_falls_back_and_flags(network, aliases):
    r = resolve_mention(m(kind="span", **{"from": "Delta"}, to="Hotel", road="Mystery Rd"), network, aliases)
    assert {"road_unmapped", "ambiguous"} <= set(r.flags)


def test_span_off_the_named_road_is_flagged(network, aliases):
    r = resolve_mention(m(kind="span", **{"from": "Alpha"}, to="Bravo", road="Road Two"), network, aliases)
    assert "road_mismatch" in r.flags


def test_span_from_feature_with_node_and_without(network, aliases):
    with_node = resolve_mention(m(kind="span", **{"from": "Test Pass"}, to="Delta"), network, aliases)
    assert edges(with_node) == ["C__D", "Y__C"]
    no_node = resolve_mention(m(kind="span", **{"from": "Test Tunnel"}, to="Delta"), network, aliases)
    assert no_node.claims == () and "feature_endpoint" in no_node.flags


def test_unmapped_name_proposes_nothing(network, aliases):
    r = resolve_mention(m(kind="span", **{"from": "Origin"}, to="Nowhere"), network, aliases)
    assert r.claims == () and r.unmapped == ("Nowhere",) and r.flags == ("UNMAPPED",) and r.needs_review


# --- point ---------------------------------------------------------------------------------

def test_point_on_feature_uses_its_edges(network, aliases):
    r = resolve_mention(m(kind="point", place="North Gate"), network, aliases)
    assert edges(r) == ["B__C"] and not r.needs_review


def test_point_on_plain_node_proposes_incident_edges_for_review(network, aliases):
    r = resolve_mention(m(kind="point", place="Bee"), network, aliases)
    assert edges(r) == ["A__B", "B__C", "B__E"]
    assert all("point_on_node" in c.flags for c in r.claims) and r.needs_review


# --- beyond --------------------------------------------------------------------------------

def test_beyond_follows_arrival_road_to_next_junction(network, aliases):
    # Owner rule (18 Dec): "beyond X" follows the road through X and stops at its end or next junction.
    # Bravo is reached on R1; R1 continues to Charlie, a junction, so the stretch ends there.
    r = resolve_mention(m(kind="beyond", place="Bravo"), network, aliases)
    assert edges(r) == ["B__C"]
    assert all("open_ended" in c.flags for c in r.claims)


def test_beyond_towards_a_place(network, aliases):
    r = resolve_mention(m(kind="beyond", place="Charlie", direction_hint="towards Bravo"), network, aliases)
    assert edges(r) == ["B__C"]  # Bravo is a junction


def test_beyond_from_a_side(network, aliases):
    r = resolve_mention(m(kind="beyond", place="Xray", direction_hint="from Origin side"), network, aliases)
    assert edges(r) == ["X__Y"]


def test_beyond_with_unreadable_hint_falls_back_and_flags(network, aliases):
    r = resolve_mention(m(kind="beyond", place="Delta", direction_hint="near the river"), network, aliases)
    assert edges(r) == ["D__F", "F__H"] and "direction_unresolved" in r.flags  # stays on R1


def test_beyond_end_of_branch_is_flagged(network, aliases):
    r = resolve_mention(m(kind="beyond", place="Echo"), network, aliases)
    assert r.claims == () and "nothing_beyond" in r.flags


def test_beyond_feature_without_node_measures_from_far_end(network, aliases):
    r = resolve_mention(m(kind="beyond", place="Test Tunnel"), network, aliases)
    assert "B__C" not in edges(r) and "C__D" in edges(r) and "feature_anchor" in r.flags


# --- upto ----------------------------------------------------------------------------------

def test_upto_open_states_path_and_infers_closure_beyond(network, aliases):
    r = resolve_mention(m(kind="upto", place="Charlie", status="open"), network, aliases)
    assert edges(r, inferred=False) == ["A__B", "B__C", "O__A"]
    assert {c.status for c in r.claims if not c.inferred} == {"NO_CLOSURE_REPORTED"}
    assert edges(r, inferred=True) == ["C__D"]  # R1 beyond Charlie, up to the Delta junction
    assert all(c.status == "CLOSED" and "inferred" in c.flags for c in r.claims if c.inferred)
    assert r.needs_review


def test_upto_restricted_also_infers(network, aliases):
    r = resolve_mention(m(kind="upto", place="Charlie", status="restricted",
                          restriction={"vehicle": "4x4_chains"}), network, aliases)
    stated = [c for c in r.claims if not c.inferred]
    assert stated[0].restriction["vehicle"] == "4x4_chains"
    assert edges(r, inferred=True) and all(c.restriction is None for c in r.claims if c.inferred)


def test_upto_closed_infers_nothing(network, aliases):
    r = resolve_mention(m(kind="upto", place="Charlie", status="closed"), network, aliases)
    assert edges(r, inferred=True) == []


def test_upto_from_another_side(network, aliases):
    r = resolve_mention(m(kind="upto", place="Delta", status="open", direction_hint="from Hotel side"),
                        network, aliases)
    assert edges(r, inferred=False) == ["D__F", "D__G", "F__H", "G__H"]
    assert "C__D" in edges(r, inferred=True)


def test_upto_feature_includes_the_feature(network, aliases):
    r = resolve_mention(m(kind="upto", place="Test Tunnel", status="open"), network, aliases)
    assert "B__C" in edges(r, inferred=False)


# --- road ----------------------------------------------------------------------------------

def test_road_covers_whole_road_flagged_broad(network, aliases):
    r = resolve_mention(m(kind="road", road="Road Two"), network, aliases)
    assert edges(r) == ["B__E"] and all("broad" in c.flags for c in r.claims)


def test_unknown_road_is_unmapped(network, aliases):
    r = resolve_mention(m(kind="road", road="Mystery Rd"), network, aliases)
    assert r.unmapped == ("Mystery Rd",)


def test_resolution_is_deterministic(network, aliases):
    mention = m(kind="beyond", place="Bravo")
    assert resolve_mention(mention, network, aliases) == resolve_mention(mention, network, aliases)


def test_proposed_network_and_aliases_load():
    """The proposal must load with the real loaders (this checks structure only, not geography)."""
    import json
    from pathlib import Path
    from src.resolve.aliases import build_alias_table
    from src.resolve.network import network_from_dict
    data = Path(__file__).parent.parent / "data"
    net = network_from_dict(json.loads((data / "network.proposed.json").read_text(encoding="utf-8")))
    aliases = build_alias_table(net, json.loads((data / "aliases.proposed.json").read_text(encoding="utf-8")))
    proposal = json.loads((data / "network.proposed.json").read_text(encoding="utf-8"))
    for item in proposal["nodes"] + proposal["edges"] + proposal["features"]:
        assert item["source"] and item["confidence"] in ("high", "medium", "low"), item["id"]
    seen_in = json.loads((data / "aliases.proposed.json").read_text(encoding="utf-8"))["seen_in"]
    advisories = {p.stem for p in (data / "advisories").glob("[!_]*.json")}
    for spelling, ids in seen_in.items():
        assert ids and set(ids) <= advisories, spelling
    assert aliases.place("Gramphoo") == "GRAMPHU"


def test_beyond_takes_the_named_road(network, aliases):
    r = resolve_mention(m(kind="beyond", place="Bravo", road="Road Two"), network, aliases)
    assert edges(r) == ["B__E"]


def test_beyond_does_not_pass_a_junction(network, aliases):
    r = resolve_mention(m(kind="beyond", place="Alpha"), network, aliases)
    assert edges(r) == ["A__B"]  # Bravo is a junction; R3 (Alpha-Xray) is a different road


def test_edge_with_two_roads_is_on_both():
    from src.resolve.network import network_from_dict
    net = network_from_dict({"nodes": [{"id": "P"}, {"id": "Q"}], "origin": "P",
                             "edges": [{"id": "P__Q", "a": "P", "b": "Q", "road": "R5", "also_roads": ["R6"]}]})
    assert net.edges_on_road("R5") == net.edges_on_road("R6") == ["P__Q"]
