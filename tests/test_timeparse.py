"""Time resolution tests. Year 2000 dates are synthetic on purpose."""

from datetime import datetime, timedelta, timezone

import pytest

from src.state.timeparse import IST, parse_clock, parse_date, resolve_time

PUB = datetime(2000, 1, 5, 10, 30, tzinfo=IST)  # published 5 Jan 2000, 10:30 IST


def at(day: int, hour: int = 0, minute: int = 0, month: int = 1, year: int = 2000) -> datetime:
    """An IST datetime."""
    return datetime(year, month, day, hour, minute, tzinfo=IST)


@pytest.mark.parametrize("text", [None, "", "   "])
def test_missing_time_is_published_at(text):
    r = resolve_time(text, PUB)
    assert (r.reported_at, r.rule) == (PUB, "published_at")


@pytest.mark.parametrize("text", ["today", "Today morning", "aaj", "आज"])
def test_today_is_published_at(text):
    assert resolve_time(text, PUB).reported_at == PUB


@pytest.mark.parametrize("text", ["since morning", "subah se", "सुबह से"])
def test_since_morning_keeps_publish_time_and_records_start(text):
    r = resolve_time(text, PUB)
    assert r.reported_at == PUB and r.effective_from == at(5, 6) and r.rule == "since_morning"


def test_since_morning_never_starts_after_publish():
    early = at(5, 5)
    assert resolve_time("since morning", early).effective_from == early


def test_yesterday_is_previous_date_only():
    r = resolve_time("yesterday", PUB)
    assert (r.reported_at, r.rule) == (at(4), "yesterday_date_only")


def test_since_yesterday_is_reported_now():
    r = resolve_time("since yesterday", PUB)
    assert r.reported_at == PUB and r.effective_from == at(4)


@pytest.mark.parametrize("text", ["kal", "kal se"])
def test_ambiguous_kal_is_not_interpreted(text):
    assert resolve_time(text, PUB).reported_at == PUB


@pytest.mark.parametrize("text, expected", [
    ("3 Jan", at(3)), ("3rd January", at(3)), ("Jan 3", at(3)), ("January 3, 2000", at(3)),
    ("03/01/2000", at(3)), ("3.1.00", at(3)), ("3-1-2000", at(3)), ("३ जनवरी", at(3)),
    ("2 Jan at 4 PM", at(2, 16)), ("on 2nd Jan 1430 hrs", at(2, 14, 30)),
])
def test_explicit_past_dates(text, expected):
    assert resolve_time(text, PUB).reported_at == expected


def test_missing_year_rolls_back_to_last_year():
    pub = datetime(2000, 1, 2, 9, 0, tzinfo=IST)
    assert resolve_time("30 Dec", pub).reported_at == at(30, month=12, year=1999)


def test_feb_29_without_year_uses_the_leap_year():
    pub = datetime(2001, 3, 2, 9, 0, tzinfo=IST)  # 2001 is not a leap year, 2000 is
    assert resolve_time("29 Feb", pub).reported_at == at(29, month=2, year=2000)


def test_future_date_is_ignored():
    r = resolve_time("20 Jan", PUB)
    assert (r.reported_at, r.rule) == (PUB, "future_date_ignored")


def test_same_day_date_is_published_at():
    assert resolve_time("5 Jan", PUB).reported_at == PUB


@pytest.mark.parametrize("text, expected", [("at 8 AM", at(5, 8)), ("8:15 a.m.", at(5, 8, 15)), ("0700 hrs", at(5, 7))])
def test_clock_time_today(text, expected):
    assert resolve_time(text, PUB).reported_at == expected


def test_clock_after_publish_is_ignored():
    r = resolve_time("at 4 PM", PUB)
    assert (r.reported_at, r.rule) == (PUB, "clock_after_publish_ignored")


def test_utc_published_at_is_resolved_in_ist():
    pub_utc = datetime(2000, 1, 4, 20, 0, tzinfo=timezone.utc)  # = 5 Jan 01:30 IST
    r = resolve_time("yesterday", pub_utc)
    assert r.reported_at == at(4)


def test_ist_day_boundary():
    just_after_midnight = at(5, 0, 5)
    assert resolve_time("yesterday", just_after_midnight).reported_at == at(4)
    assert resolve_time("today", just_after_midnight).reported_at.date() == just_after_midnight.date()


def test_nothing_is_ever_after_publish():
    for text in ["today", "at 11 PM", "since 9 PM", "5 Jan 11 PM", "tomorrow", "next week"]:
        assert resolve_time(text, PUB).reported_at <= PUB, text


def test_naive_published_at_is_refused():
    with pytest.raises(ValueError):
        resolve_time("today", datetime(2000, 1, 5))


def test_parse_helpers_reject_invalid():
    assert parse_date("31/02/2000", PUB.date()) is None
    assert parse_clock("25:00 hrs") is None
    assert parse_clock("10") is None
