"""Fold, staleness, duration class and event-building tests. All events are synthetic.

Test dates use the year 2000 on purpose so nobody mistakes them for real reports.
"""

import random
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from src.extract.schema import Mention
from src.resolve.resolve import resolve_mention
from src.state.events import Event, Retraction, events_from_resolution
from src.state.fold import edge_state, history, latest_event, state_at
from src.state.staleness import duration_class, load_staleness, staleness_from_dict
from src.state.timeparse import IST

RULES = load_staleness(Path(__file__).parent.parent / "data" / "staleness.json")
T0 = datetime(2000, 1, 1, 9, 0, tzinfo=IST)


def ev(edge="E1", status="CLOSED", hours=0.0, source="police_post", publish="p1",
       recorded_hours=None, duration="normal", eid=None) -> Event:
    """A synthetic event `hours` after T0."""
    reported = T0 + timedelta(hours=hours)
    recorded = T0 + timedelta(hours=hours if recorded_hours is None else recorded_hours)
    return Event(
        event_id=eid or f"{edge}-{status}-{hours}-{source}-{publish}", edge_id=edge, status=status,
        restriction=None, time_window=None, duration_class=duration, reported_at=reported,
        recorded_at=recorded, advisory_id="synthetic", source_type=source, evidence="SYNTHETIC.",
        inferred=False, flags=(), publish_id=publish, time_rule="published_at")


def status_at(events, hours, retractions=(), edge="E1") -> str:
    """Status of one edge `hours` after T0."""
    return state_at(events, list(retractions), [edge], T0 + timedelta(hours=hours), RULES)[edge].status


# --- fold ----------------------------------------------------------------------------------

def test_newest_reported_wins_and_as_of_ignores_later_events():
    events = [ev(status="CLOSED", hours=0, publish="p1"), ev(status="NO_CLOSURE_REPORTED", hours=5, publish="p2")]
    assert status_at(events, 1) == "CLOSED"
    assert status_at(events, 5) == "NO_CLOSURE_REPORTED"
    assert status_at(events, -1) == "UNKNOWN"


def test_tie_goes_to_more_authoritative_source():
    news = ev(status="NO_CLOSURE_REPORTED", source="news_report", publish="p1")
    police = ev(status="CLOSED", source="police_post", publish="p2")
    pwd = ev(status="RESTRICTED", source="pwd", publish="p3")
    assert status_at([news, police, pwd], 0) == "CLOSED"
    assert status_at([news, pwd], 0) == "RESTRICTED"


def test_equal_authority_tie_goes_to_later_publish():
    first = ev(status="CLOSED", source="pwd", publish="p1", recorded_hours=1)
    later = ev(status="RESTRICTED", source="bro", publish="p2", recorded_hours=2)
    assert status_at([later, first], 0) == "RESTRICTED"


def test_retraction_removes_a_publish_at_every_moment():
    events = [ev(status="NO_CLOSURE_REPORTED", hours=0, publish="good"), ev(status="CLOSED", hours=2, publish="bad")]
    retraction = Retraction("bad", recorded_at=T0 + timedelta(hours=10), reason="wrong stretch")
    assert status_at(events, 3) == "CLOSED"
    assert status_at(events, 3, [retraction]) == "NO_CLOSURE_REPORTED"


def test_absence_is_not_evidence():
    events = [ev(edge="E1", status="CLOSED", hours=0, publish="p1"),
              ev(edge="E2", status="NO_CLOSURE_REPORTED", hours=5, publish="p2")]
    assert status_at(events, 6, edge="E1") == "CLOSED"


def _many_events(seed: int) -> list[Event]:
    """A varied synthetic log with ties, several edges and sources."""
    rng = random.Random(seed)
    statuses = ["CLOSED", "RESTRICTED", "NO_CLOSURE_REPORTED"]
    sources = ["police_post", "district_admin", "pwd", "bro", "news_report"]
    return [ev(edge=f"E{rng.randint(1, 4)}", status=rng.choice(statuses), hours=rng.randint(0, 6),
               source=rng.choice(sources), publish=f"p{i}", recorded_hours=rng.randint(0, 9))
            for i in range(60)]


def test_fold_is_deterministic_and_insertion_order_independent():
    events = _many_events(seed=7)
    retractions = [Retraction("p3", T0, "x"), Retraction("p11", T0, "y")]
    edges = ["E1", "E2", "E3", "E4", "E5"]
    expected = state_at(events, retractions, edges, T0 + timedelta(hours=4), RULES)
    rng = random.Random(42)
    for _ in range(20):
        shuffled = events[:]
        rng.shuffle(shuffled)
        assert state_at(shuffled, retractions[::-1], edges, T0 + timedelta(hours=4), RULES) == expected
    assert expected["E5"].status == "UNKNOWN"


def test_naive_as_of_is_refused():
    with pytest.raises(ValueError, match="timezone-aware"):
        latest_event([ev()], "E1", datetime(2000, 1, 1), set())


def test_history_is_ordered_and_marks_retractions():
    events = [ev(status="CLOSED", hours=4, publish="p2"), ev(status="RESTRICTED", hours=1, publish="p1"),
              ev(edge="E9", hours=2, publish="p3")]
    entries = history(events, [Retraction("p2", T0, "x")], "E1")
    assert [(e.event.status, e.retracted) for e in entries] == [("RESTRICTED", False), ("CLOSED", True)]


# --- staleness -----------------------------------------------------------------------------

@pytest.mark.parametrize("status, duration, hours", [
    ("CLOSED", "until_further_orders", 168), ("CLOSED", "seasonal", 720), ("CLOSED", "normal", 24),
    ("RESTRICTED", "normal", 12), ("RESTRICTED", "until_further_orders", 12),
    ("NO_CLOSURE_REPORTED", "normal", 12),
])
def test_each_staleness_row(status, duration, hours):
    event = ev(status=status, duration=duration)
    fresh = edge_state("E1", event, T0 + timedelta(hours=hours), RULES)
    faded = edge_state("E1", event, T0 + timedelta(hours=hours, minutes=1), RULES)
    assert fresh.fresh_for == timedelta(hours=hours)
    assert not fresh.stale and faded.stale


def test_stale_status_fades_but_is_never_hidden():
    state = edge_state("E1", ev(status="CLOSED"), T0 + timedelta(hours=30), RULES)
    assert state.status == "CLOSED" and state.stale and state.age == timedelta(hours=30)


def test_unknown_only_without_events():
    state = edge_state("E1", None, T0, RULES)
    assert state.status == "UNKNOWN" and state.event is None and not state.stale


def test_staleness_config_errors():
    with pytest.raises(ValueError, match="duplicate"):
        staleness_from_dict({"rules": [{"status": "CLOSED", "duration_class": "*", "fresh_hours": 1}] * 2})
    with pytest.raises(ValueError, match="no row"):
        staleness_from_dict({"rules": []}).fresh_for("CLOSED", "normal")


@pytest.mark.parametrize("text, expected", [
    ("until further orders", "until_further_orders"), ("Till Further Notice", "until_further_orders"),
    ("agle aadesh tak", "until_further_orders"), ("अगले आदेशों तक", "until_further_orders"),
    ("अग्रिम आदेश तक", "until_further_orders"),
    ("for the winter season", "seasonal"), ("शीतकाल के लिए", "seasonal"),
    ("for two days", "normal"), (None, "normal"), ("", "normal"),
])
def test_duration_class_keywords(text, expected):
    assert duration_class(text) == expected


# --- events from a resolved mention ----------------------------------------------------------

def test_events_from_resolution_carry_source_time_and_ids(network, aliases):
    mention = Mention.model_validate({
        "kind": "upto", "place": "Charlie", "status": "open", "duration_text": None,
        "time_text": "since morning", "evidence": "SYNTHETIC road open up to Charlie since morning."})
    published = datetime(2000, 1, 1, 10, 0, tzinfo=IST)
    kwargs = dict(advisory_id="syn1", source_type="police_post", published_at=published,
                  publish_id="pub1", recorded_at=published + timedelta(minutes=5))
    events = events_from_resolution(resolve_mention(mention, network, aliases), mention, **kwargs)
    assert {e.reported_at for e in events} == {published}
    assert {e.time_rule for e in events} == {"since_morning"}
    assert any(e.inferred for e in events) and len({e.event_id for e in events}) == len(events)
    again = events_from_resolution(resolve_mention(mention, network, aliases), mention, **kwargs)
    assert [e.event_id for e in again] == [e.event_id for e in events]
