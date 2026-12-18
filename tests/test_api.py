"""Operator/guest flow on a LocalStore with the synthetic network (no AWS): the smoke test, offline."""

import json
import re
from datetime import datetime, timedelta, timezone
from pathlib import Path

import pytest

from src.api.handler import handle, route, HttpError
from src.api.pages import guest_page, strip_html
from src.api.service import Service
from src.api.store import LocalStore, event_from_dict, event_to_dict
from src.common.models import Advisory
from src.extract.extract import ModelCall, run_from_text, run_to_json
from src.resolve.network import load_network
from src.state.staleness import load_staleness

FIX = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parent.parent
T0 = datetime(2000, 1, 1, 12, 0, tzinfo=timezone.utc)
TOKEN = "test-token"


class Clock:
    def __init__(self) -> None:
        self.now = T0

    def __call__(self) -> datetime:
        return self.now


def fake_extractor(advisory: Advisory) -> dict:
    raw = (FIX / "response_synthetic.json").read_text(encoding="utf-8")
    return run_to_json(run_from_text(advisory, ModelCall(raw, model="fixture"), dry_run=True))


@pytest.fixture
def svc(tmp_path):
    network = load_network(FIX / "synthetic_network.json")
    aliases = json.loads((FIX / "synthetic_aliases.json").read_text(encoding="utf-8"))
    return Service(LocalStore(tmp_path), network, aliases, load_staleness(ROOT / "data" / "staleness.json"),
                   fake_extractor, clock=Clock())


def advisory() -> Advisory:
    return Advisory.model_validate(json.loads((FIX / "advisory_synthetic.json").read_text(encoding="utf-8")))


def call(svc, method, path, body=None, query=None, token=TOKEN):
    return route(svc, method, path, query or {}, {"x-operator-token": token}, body or {}, TOKEN)


def test_full_flow_draft_review_approve_state_history_retract(svc):
    pub = svc.draft(advisory())
    review = svc.review(pub["publish_id"])
    # The fixture's "Delta is closed due to an avalanche." is not in the text -> rejected, never resolved.
    assert any(r["reason"] == "rejected_evidence" for r in review["rejected"])
    claims = [c for m in review["mentions"] for c in m["claims"]]
    assert claims and all(c["from_status"] == "UNKNOWN" for c in claims)
    approved = [c["claim_id"] for c in claims if c["default_approved"]]
    events = svc.approve(pub["publish_id"], approved)
    assert len(events) == len(approved)
    rows = {r["edge_id"]: r for r in svc.guest_rows()}
    assert {r["status"] for r in rows.values()} >= {"CLOSED", "RESTRICTED"}
    edge = events[0].edge_id
    assert svc.edge_history(edge)[0]["evidence"] == events[0].evidence
    with pytest.raises(ValueError):
        svc.approve(pub["publish_id"], approved)  # a publish is approved once
    svc.retract(pub["publish_id"], "test")
    assert all(r["status"] == "UNKNOWN" for r in svc.guest_rows())
    assert svc.edge_history(edge)[0]["retracted"] is True  # kept, struck through


def test_unchecked_claims_are_not_published(svc):
    pub = svc.draft(advisory())
    assert svc.approve(pub["publish_id"], []) == []
    assert all(r["status"] == "UNKNOWN" for r in svc.guest_rows())


def test_alias_fix_reresolves_without_calling_the_model_again(svc):
    calls = []
    svc.extractor = lambda a: calls.append(a.id) or fake_extractor(a)
    adv = advisory().model_copy(update={"raw_text": advisory().raw_text + "\nZulu to Charlie closed."})
    raw = {"mentions": [{"kind": "span", "from": "Zulu", "to": "Charlie", "status": "closed",
                         "evidence": "Zulu to Charlie closed."}]}
    run = run_to_json(run_from_text(adv, ModelCall(json.dumps(raw), model="fixture"), dry_run=True))
    pub = svc.draft(adv, run=run)
    assert svc.review(pub["publish_id"])["unmapped"] == ["Zulu"]
    svc.add_alias("Zulu", "B")
    review = svc.review(pub["publish_id"])
    assert review["unmapped"] == [] and review["mentions"][0]["claims"]
    assert calls == []
    with pytest.raises(ValueError):
        svc.add_alias("Yankee", "NOT_A_PLACE")


def test_time_slider_shows_the_past_and_retraction_applies_at_every_time(svc):
    pub = svc.draft(advisory())
    ids = [c["claim_id"] for m in svc.review(pub["publish_id"])["mentions"] for c in m["claims"]]
    svc.approve(pub["publish_id"], ids)
    before = advisory().published_at - timedelta(hours=1)
    assert all(r["status"] == "UNKNOWN" for r in svc.guest_rows(before))
    svc.clock.now = T0 + timedelta(days=40)
    rows = svc.guest_rows()
    assert any(r["stale"] for r in rows if r["status"] != "UNKNOWN")  # faded, not hidden


def test_operator_routes_need_the_token(svc):
    for method, path in [("POST", "/api/draft"), ("GET", "/api/publishes"), ("POST", "/api/approve"),
                         ("POST", "/api/retract"), ("POST", "/api/alias")]:
        with pytest.raises(HttpError) as e:
            call(svc, method, path, token="wrong")
        assert e.value.code == 401
    with pytest.raises(HttpError):
        route(svc, "GET", "/api/publishes", {}, {"x-operator-token": ""}, {}, "")  # unset token never matches


def test_guest_routes_are_public_and_wording_never_says_safe_or_open(svc):
    pub = svc.draft(advisory())
    svc.approve(pub["publish_id"], [c["claim_id"] for m in svc.review(pub["publish_id"])["mentions"] for c in m["claims"]])
    code, ctype, page = route(svc, "GET", "/", {}, {}, {}, TOKEN)
    assert code == 200 and ctype == "text/html"
    visible = re.sub(r"<script.*?</script>|<style.*?</style>|<[^>]+>", " ", page, flags=re.S)
    assert not re.search(r"\b(safe|open)\b", visible, re.I)
    assert "Not a safety guarantee" in page
    assert len(page.encode("utf-8")) < 100_000


def test_history_quotes_the_source_sentence(svc):
    pub = svc.draft(advisory())
    svc.approve(pub["publish_id"], [c["claim_id"] for m in svc.review(pub["publish_id"])["mentions"] for c in m["claims"]])
    edge = svc.store.events()[0].edge_id
    _, _, fragment = route(svc, "GET", "/api/history", {"edge": edge}, {}, {}, TOKEN)
    assert "Source text:" in fragment
    with pytest.raises(HttpError):
        route(svc, "GET", "/api/history", {"edge": "NOPE"}, {}, {}, TOKEN)


def test_bad_as_of_is_a_400(svc):
    for bad in ("yesterday", "2000-01-01T00:00:00"):
        with pytest.raises(HttpError) as e:
            route(svc, "GET", "/api/state", {"as_of": bad}, {}, {}, TOKEN)
        assert e.value.code == 400


def test_lambda_event_shape(svc):
    res = handle({"requestContext": {"http": {"method": "GET"}}, "rawPath": "/api/state", "rawQueryString": "",
                  "headers": {}}, svc, TOKEN)
    assert res["statusCode"] == 200 and json.loads(res["body"])
    res = handle({"requestContext": {"http": {"method": "POST"}}, "rawPath": "/api/draft", "rawQueryString": "",
                  "headers": {"X-Operator-Token": TOKEN}, "body": "{not json"}, svc, TOKEN)
    assert res["statusCode"] == 400


def test_pasted_advisory_needs_text_time_and_publisher(svc):
    for missing in ("raw_text", "published_at", "publisher"):
        body = {"advisory": {"raw_text": "Alpha closed.", "published_at": "2000-01-01T09:00:00+05:30",
                             "publisher": "X", "source_type": "police_post", "language": "en"}}
        body["advisory"][missing] = ""
        with pytest.raises(HttpError) as e:
            call(svc, "POST", "/api/draft", body)
        assert e.value.code == 400


def test_event_round_trip_through_the_store(svc):
    pub = svc.draft(advisory())
    events = svc.approve(pub["publish_id"], [c["claim_id"] for m in svc.review(pub["publish_id"])["mentions"] for c in m["claims"]])
    assert [event_from_dict(event_to_dict(e)) for e in events] == events
    assert sorted(svc.store.events(), key=lambda e: e.event_id) == sorted(events, key=lambda e: e.event_id)


def test_offline_pipeline_end_to_end(capsys):
    from scripts.offline_pipeline import main
    assert main() == 0
    assert "OFFLINE PIPELINE OK" in capsys.readouterr().out


# --- idempotent publish ---------------------------------------------------------------------------

def _publish_all(svc):
    pub = svc.draft(advisory())
    ids = [c["claim_id"] for m in svc.review(pub["publish_id"])["mentions"] for c in m["claims"]]
    return pub, svc.approve(pub["publish_id"], ids)


def test_same_advisory_published_twice_writes_no_duplicate_events(svc):
    _, first = _publish_all(svc)
    rows_once = svc.guest_rows()
    svc.clock.now = T0 + timedelta(minutes=5)  # a second draft at another time: a different publish_id
    pub2, second = _publish_all(svc)
    assert first and second == []
    assert len(svc.store.events()) == len(first)
    assert svc.store.get_publish(pub2["publish_id"])["duplicates_skipped"] == len(first)
    assert svc.guest_rows() == rows_once


def test_republish_after_retraction_writes_the_events_again(svc):
    pub1, first = _publish_all(svc)
    svc.retract(pub1["publish_id"], "wrong")
    svc.clock.now = T0 + timedelta(minutes=5)
    _, again = _publish_all(svc)
    assert len(again) == len(first)  # retracted claims don't count as live
    assert {r["status"] for r in svc.guest_rows()} >= {"CLOSED", "RESTRICTED"}


# --- contingency A + structured logs ---------------------------------------------------------------

def _event(method, path, body=None, token=TOKEN):
    return {"requestContext": {"http": {"method": method}, "requestId": "r1"}, "rawPath": path,
            "headers": {"X-Operator-Token": token}, "body": json.dumps(body) if body is not None else ""}


def test_model_unavailable_gives_503_and_saves_nothing(svc, capsys):
    from src.extract.parse import ExtractionError

    def refuse(advisory):
        raise ExtractionError("Bedrock refused 'x': ValidationException")

    svc.extractor = refuse
    adv = json.loads((FIX / "advisory_synthetic.json").read_text(encoding="utf-8"))
    res = handle(_event("POST", "/api/draft", {"advisory": adv}), svc, TOKEN)
    assert res["statusCode"] == 503 and "Model unavailable" in res["body"] and "Nothing was saved" in res["body"]
    assert svc.publishes() == []
    log = json.loads(capsys.readouterr().out.strip().splitlines()[-1])
    assert log["status"] == 503 and log["level"] == "error" and log["path"] == "/api/draft"
    assert TOKEN not in json.dumps(log)


def test_every_request_logs_one_json_line(svc, capsys):
    handle(_event("GET", "/api/state"), svc, TOKEN)
    lines = [json.loads(l) for l in capsys.readouterr().out.strip().splitlines()]
    assert lines[-1]["status"] == 200 and lines[-1]["level"] == "info" and "ms" in lines[-1]


def test_unexpected_errors_are_logged_and_re_raised(svc, capsys):
    svc.guest_rows = lambda *args, **kwargs: 1 / 0
    with pytest.raises(ZeroDivisionError):
        handle(_event("GET", "/api/state"), svc, TOKEN)
    assert "ZeroDivisionError" in json.loads(capsys.readouterr().out.strip().splitlines()[-1])["error"]
