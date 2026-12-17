"""Guest wording tests. Events are synthetic (year 2000, fictional publisher)."""

import re
from dataclasses import replace
from datetime import datetime, timedelta
from pathlib import Path

import pytest

from src.state.display import describe, headline
from src.state.events import Event
from src.state.fold import edge_state
from src.state.staleness import load_staleness
from src.state.timeparse import IST

RULES = load_staleness(Path(__file__).parent.parent / "data" / "staleness.json")
T0 = datetime(2000, 1, 4, 10, 0, tzinfo=IST)  # a Tuesday
BASE = Event(event_id="e", edge_id="E1", status="CLOSED", restriction=None, time_window=None,
             duration_class="normal", reported_at=T0, recorded_at=T0, advisory_id="syn",
             source_type="police_post", evidence="SYNTHETIC.", inferred=False, flags=(), publish_id="p",
             time_rule="published_at", publisher="Test Police")


def line(event: Event, hours_later: float = 0) -> str:
    """Guest line for an event, `hours_later` after it was reported."""
    return describe(edge_state("E1", event, T0 + timedelta(hours=hours_later), RULES))


def test_closed():
    assert line(BASE) == "Closed as of Tue 04 Jan 10:00, per Test Police"


def test_seasonal_closure_wording():
    seasonal = replace(BASE, duration_class="seasonal")
    assert line(seasonal) == "Seasonal closure, announced 04 Jan 2000, per Test Police"


def test_seasonal_stays_fresh_for_30_days():
    seasonal = replace(BASE, duration_class="seasonal")
    assert "may have changed" not in line(seasonal, hours_later=719)
    assert line(seasonal, hours_later=721).endswith("(30 days old, may have changed)")


def test_restricted_lists_conditions():
    event = replace(BASE, status="RESTRICTED", restriction={"vehicle": "4x4_chains", "one_way": True, "other": None},
                    time_window="10 AM to 2 PM")
    assert headline(event) == ("Restricted (4x4 with chains only, one-way, 10 AM to 2 PM) "
                               "as of Tue 04 Jan 10:00, per Test Police")


def test_no_closure_reported_wording():
    assert headline(replace(BASE, status="NO_CLOSURE_REPORTED")) == \
        "No closure reported since Tue 04 Jan 10:00, per Test Police"


def test_effective_from_is_display_only_note():
    event = replace(BASE, effective_from=T0.replace(hour=6), time_rule="since_morning")
    assert line(event) == "Closed as of Tue 04 Jan 10:00, per Test Police since about 06:00 (per 10:00 report)"


def test_stale_entry_is_faded_not_hidden():
    assert line(BASE, hours_later=30) == "Closed as of Tue 04 Jan 10:00, per Test Police (30 h old, may have changed)"


def test_unknown():
    assert describe(edge_state("E1", None, T0, RULES)) == "No information"


def test_falls_back_to_source_type_without_publisher():
    assert headline(replace(BASE, publisher="")).endswith("per police post")


@pytest.mark.parametrize("status", ["CLOSED", "RESTRICTED", "NO_CLOSURE_REPORTED"])
@pytest.mark.parametrize("duration", ["normal", "seasonal", "until_further_orders"])
@pytest.mark.parametrize("hours", [0, 100, 1000])
def test_never_says_safe_or_open(status, duration, hours):
    event = replace(BASE, status=status, duration_class=duration,
                    restriction={"vehicle": "4x4", "one_way": True, "other": None})
    text = line(event, hours).lower()
    assert not re.search(r"\b(safe|open|opened|reopened)\b", text), text
