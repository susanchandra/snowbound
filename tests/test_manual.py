"""Tier 1 manual entry: same evidence checks as model claims. Synthetic places and text only."""

import json
from datetime import timedelta
from pathlib import Path

import pytest

from src.api.handler import handle, route
from src.api.manual import ManualEntryError, build_manual, path_ends, spellings_in
from src.api.service import Service
from src.api.store import LocalStore, event_from_dict, event_to_dict
from src.common.models import Advisory
from src.resolve.aliases import build_alias_table
from src.resolve.network import load_network
from src.state.staleness import load_staleness

FIX = Path(__file__).parent / "fixtures"
ROOT = Path(__file__).parent.parent
TEXT = ("SYNTHETIC TEST TEXT, NOT A REAL ADVISORY.\n"
        "Alpha to Charlie closed due to snowfall.\n"
        "Charly to Delta - Open 4X4 vehicle with chains only.\n"
        "Road not closed beyond Delta; traffic plying normally.\n"
        "North Gate closed for repairs.\n")
TOKEN = "test-token"


@pytest.fixture
def net():
    return load_network(FIX / "synthetic_network.json")


@pytest.fixture
def aliases(net):
    return build_alias_table(net, json.loads((FIX / "synthetic_aliases.json").read_text(encoding="utf-8")))


@pytest.fixture
def svc(tmp_path, net):
    from tests.test_api import Clock
    data = json.loads((FIX / "synthetic_aliases.json").read_text(encoding="utf-8"))
    return Service(LocalStore(tmp_path), net, data, load_staleness(ROOT / "data" / "staleness.json"), clock=Clock())


def advisory(id_="synthetic_manual_01", text=TEXT) -> Advisory:
    base = json.loads((FIX / "advisory_synthetic.json").read_text(encoding="utf-8"))
    return Advisory.model_validate({**base, "id": id_, "raw_text": text, "review_status": "confirmed"})


def entry(**kw):
    base = {"edge_ids": ["A__B", "B__C"], "status": "CLOSED", "evidence": "Alpha to Charlie closed due to snowfall."}
    base.update(kw)
    return base


# --- validation ---------------------------------------------------------------------------------

def test_valid_entry_becomes_an_ordinary_checked_mention(net, aliases):
    c = build_manual(entry(), TEXT, net, aliases)
    m = c.validated.mention
    assert (m.kind, m.from_, m.to, m.status) == ("span", "Alpha", "Charlie", "closed")
    assert c.edge_ids == ("A__B", "B__C") and c.status == "CLOSED"


def test_alias_spelling_and_restriction(net, aliases):
    c = build_manual(entry(edge_ids=["C__D"], status="RESTRICTED", restriction={"vehicle": "4x4_chains"},
                           evidence="Charly to Delta - Open 4X4 vehicle with chains only."), TEXT, net, aliases)
    assert c.validated.mention.from_ == "Charly" and c.restriction == {"vehicle": "4x4_chains"}
    assert "multi_claim" not in c.validated.flags  # open + its own restriction is one claim


def test_wrong_evidence_is_rejected(net, aliases):
    with pytest.raises(ManualEntryError, match="rejected_evidence"):
        build_manual(entry(evidence="Alpha to Charlie closed due to an avalanche."), TEXT, net, aliases)


def test_partial_sentence_is_rejected_the_negation_case(net, aliases):
    # "closed beyond Delta" is a substring, but the sentence says NOT closed.
    with pytest.raises(ManualEntryError, match="partial_sentence"):
        build_manual(entry(edge_ids=["D__F"], evidence="closed beyond Delta"), TEXT, net, aliases)


def test_place_not_in_evidence_is_rejected(net, aliases):
    with pytest.raises(ManualEntryError, match="place_not_in_evidence.*Delta"):
        build_manual(entry(edge_ids=["A__B", "B__C", "C__D"]), TEXT, net, aliases)


def test_feature_covering_exactly_the_stretches_counts_as_named(net, aliases):
    c = build_manual(entry(edge_ids=["B__C"], evidence="North Gate closed for repairs."), TEXT, net, aliases)
    assert c.validated.mention.kind == "point" and c.validated.mention.place == "North Gate"


def test_unicode_and_whitespace_normalisation(net, aliases):
    c = build_manual(entry(evidence="Alpha  to Charlie\u00a0closed due to snowfall."), TEXT, net, aliases)
    assert c.edge_ids == ("A__B", "B__C")


@pytest.mark.parametrize("edges, msg", [
    ([], "at least one"), (["NOPE"], "unknown"), (["A__B", "C__D"], "continuous"),
    (["A__B", "B__C", "B__E"], "continuous"), (["A__B", "A__B"], "twice"),
])
def test_stretches_must_form_one_route(net, edges, msg):
    with pytest.raises(ManualEntryError, match=msg):
        path_ends(net, edges)


@pytest.mark.parametrize("kw, msg", [
    ({"status": "OPEN"}, "status must be"), ({"status": "RESTRICTED"}, "needs a restriction"),
    ({"restriction": {"vehicle": "4x4"}}, "only goes with RESTRICTED"), ({"evidence": "  "}, "paste the exact"),
])
def test_entry_fields(net, aliases, kw, msg):
    with pytest.raises(ManualEntryError, match=msg):
        build_manual(entry(**kw), TEXT, net, aliases)


def test_spellings_are_whole_words(aliases):
    assert "A" not in spellings_in("Alphabet road closed", aliases)
    assert spellings_in("Bee to Charly closed", aliases) == {"B": "Bee", "C": "Charly"}


# --- flow ----------------------------------------------------------------------------------------

def test_manual_flow_review_approve_history_retract_and_idempotent(svc):
    pub = svc.draft_manual(advisory(), [entry()])
    review = svc.review(pub["publish_id"])
    assert review["method"] == "manual" and review["mentions"][0]["claims"]
    ids = [c["claim_id"] for m in review["mentions"] for c in m["claims"]]
    events = svc.approve(pub["publish_id"], ids)
    assert {e.edge_id for e in events} == {"A__B", "B__C"} and all(e.method == "manual" for e in events)
    assert {r["edge_id"]: r["status"] for r in svc.guest_rows()}["A__B"] == "CLOSED"
    assert svc.edge_history("A__B")[0]["method"] == "manual"
    svc.clock.now += timedelta(minutes=5)
    again = svc.draft_manual(advisory(), [entry()])
    assert svc.approve(again["publish_id"], ids) == []  # idempotent publish holds for manual entries
    svc.retract(pub["publish_id"], "test")
    assert {r["edge_id"]: r["status"] for r in svc.guest_rows()}["A__B"] == "UNKNOWN"


def test_one_bad_entry_saves_nothing(svc):
    with pytest.raises(ManualEntryError, match="entry 2"):
        svc.draft_manual(advisory(), [entry(), entry(evidence="invented sentence about Alpha and Charlie")])
    assert svc.publishes() == []


def test_model_events_record_their_model(svc):
    from tests.test_api import fake_extractor
    svc.extractor = fake_extractor
    pub = svc.draft(advisory())
    ids = [c["claim_id"] for m in svc.review(pub["publish_id"])["mentions"] for c in m["claims"]]
    assert all(e.method == "model:fixture" for e in svc.approve(pub["publish_id"], ids))


def test_method_survives_storage_and_old_events_default_empty(svc):
    pub = svc.draft_manual(advisory(), [entry()])
    ids = [c["claim_id"] for m in svc.review(pub["publish_id"])["mentions"] for c in m["claims"]]
    e = svc.approve(pub["publish_id"], ids)[0]
    assert event_from_dict(event_to_dict(e)).method == "manual"
    old = {k: v for k, v in event_to_dict(e).items() if k != "method"}
    assert event_from_dict(old).method == ""


def test_smoke_events_stay_out_of_guest_views(svc):
    pub = svc.draft_manual(advisory("smoke_test_01"), [entry()])
    ids = [c["claim_id"] for m in svc.review(pub["publish_id"])["mentions"] for c in m["claims"]]
    svc.approve(pub["publish_id"], ids)
    assert all(r["status"] == "UNKNOWN" for r in svc.guest_rows())
    assert {r["edge_id"]: r["status"] for r in svc.guest_rows(test=True)}["A__B"] == "CLOSED"
    assert svc.edge_history("A__B") == [] and svc.edge_history("A__B", test=True)


def test_manual_route_and_errors(svc):
    def post(body):
        return route(svc, "POST", "/api/manual", {}, {"x-operator-token": TOKEN}, body, TOKEN)
    adv = advisory().model_dump(mode="json")
    adv.pop("review_status")
    code, _, review = post({"advisory": adv, "entries": [entry()]})
    assert code == 200 and review["method"] == "manual"
    res = handle({"requestContext": {"http": {"method": "POST"}}, "rawPath": "/api/manual",
                  "headers": {"X-Operator-Token": TOKEN},
                  "body": json.dumps({"advisory": adv, "entries": [entry(evidence="Alpha closed")]})}, svc, TOKEN)
    assert res["statusCode"] == 400 and "entry 1" in res["body"]
    code, _, net = route(svc, "GET", "/api/network", {}, {}, {}, TOKEN)
    assert [r["edge_id"] for r in net] == svc.order


def test_unconfirmed_saved_advisory_is_refused(svc):
    from src.api.handler import HttpError
    pending = advisory("pending_01").model_copy(update={"review_status": "pending_human"})
    svc.store.put_advisory(pending.model_dump(mode="json"))
    with pytest.raises(HttpError, match="not confirmed"):
        route(svc, "POST", "/api/manual", {}, {"x-operator-token": TOKEN},
              {"advisory_id": "pending_01", "entries": [entry()]}, TOKEN)


# --- batch preparation from human labels (scripts/prepare_batch.py) ------------------------------

def test_batch_finds_the_single_supporting_line_and_groups_stretches(net, aliases):
    from scripts.prepare_batch import prepare
    adv = {"raw_text": TEXT.replace("North Gate closed for repairs.\n", "")}  # else B__C has 2 supporting lines
    label = {"expected": [{"edge": "A__B", "status": "CLOSED"}, {"edge": "B__C", "status": "CLOSED"},
                          {"edge": "C__D", "status": "RESTRICTED", "restriction": {"vehicle": "4x4_chains"}}]}
    entries, needs = prepare(adv, label, net, aliases)
    assert needs == []
    assert {(tuple(e["edge_ids"]), e["evidence"]) for e in entries} == {
        (("A__B", "B__C"), "Alpha to Charlie closed due to snowfall."),
        (("C__D",), "Charly to Delta - Open 4X4 vehicle with chains only.")}


def test_batch_two_supporting_lines_need_evidence(net, aliases):
    from scripts.prepare_batch import prepare
    # "Alpha to Charlie closed" and "North Gate closed" (a feature on B__C) both support B__C: not guessed.
    entries, needs = prepare({"raw_text": TEXT}, {"expected": [{"edge": "B__C", "status": "CLOSED"}]}, net, aliases)
    assert entries == [] and needs[0]["why"] == "2 lines could support it"


def test_batch_never_guesses(net, aliases):
    from scripts.prepare_batch import prepare
    label = {"expected": [
        {"edge": "D__F", "status": "CLOSED"},                 # only "not closed beyond Delta" mentions it: no line
        {"edge": "A__B", "status": "NO_CLOSURE_REPORTED"},     # the only line says closed: status disagrees
        {"edge": "C__D", "status": "RESTRICTED"},              # no vehicle and no time window in the line
    ]}
    entries, needs = prepare({"raw_text": TEXT}, label, net, aliases)
    assert entries == [] and {n["edge"] for n in needs} == {"D__F", "A__B", "C__D"}


def test_batch_takes_a_time_window_verbatim(net, aliases):
    from scripts.prepare_batch import prepare
    text = TEXT + "Alpha to Bravo restricted 10:00 AM to 02:00 PM.\n"
    entries, needs = prepare({"raw_text": text}, {"expected": [{"edge": "A__B", "status": "RESTRICTED"}]}, net, aliases)
    assert needs == [] and entries[0]["time_window"] == "10:00 AM to 02:00 PM"


def test_batch_partial_cover_goes_to_needs_evidence(net, aliases):
    from scripts.prepare_batch import prepare
    # Label covers only A__B, but the only line names Alpha..Charlie: the ends don't match -> needs evidence.
    entries, needs = prepare({"raw_text": TEXT}, {"expected": [{"edge": "A__B", "status": "CLOSED"}]}, net, aliases)
    assert entries == [] and "check failed" in needs[0]["why"]


def test_smoke_events_do_not_shape_the_guest_slider(svc):
    """Regression (found on the live page 18 Dec): the slider range started at the smoke test's time."""
    pub = svc.draft_manual(advisory("smoke_test_02"), [entry()])
    svc.approve(pub["publish_id"], [c["claim_id"] for m in svc.review(pub["publish_id"])["mentions"] for c in m["claims"]])
    assert svc.events(test=True) and svc.time_range() is None


# --- "closed beyond X" lines (18/19 Dec, Kullu order "movement beyond Gulaba is prohibited") ---------

BEYOND_TEXT = TEXT + "Road closed beyond Delta until further orders.\n"


def test_beyond_line_accepted_when_stretches_match_the_resolver(net, aliases):
    from src.api.manual import build_manual
    c = build_manual(entry(edge_ids=["D__F", "F__H"], evidence="Road closed beyond Delta until further orders."),
                     BEYOND_TEXT, net, aliases)
    assert c.validated.mention.kind == "beyond" and c.validated.mention.place == "Delta"
    assert c.edge_ids == ("D__F", "F__H")


@pytest.mark.parametrize("edges", [["D__F"], ["C__D", "D__F", "F__H"], ["D__G", "G__H"]])
def test_beyond_line_refused_when_stretches_differ(net, aliases, edges):
    from src.api.manual import ManualEntryError, build_manual
    with pytest.raises(ManualEntryError, match="place_not_in_evidence"):
        build_manual(entry(edge_ids=edges, evidence="Road closed beyond Delta until further orders."),
                     BEYOND_TEXT, net, aliases)


def test_without_the_word_beyond_one_named_end_is_still_refused(net, aliases):
    from src.api.manual import ManualEntryError, build_manual
    text = TEXT + "Delta road closed until further orders.\n"
    with pytest.raises(ManualEntryError, match="place_not_in_evidence"):
        build_manual(entry(edge_ids=["D__F", "F__H"], evidence="Delta road closed until further orders."), text, net, aliases)


def test_prepared_from_reference_labels_method(svc):
    from src.api.pages import method_label
    adv = advisory().model_dump(mode="json"); adv.pop("review_status")
    post = lambda body: route(svc, "POST", "/api/manual", {}, {"x-operator-token": TOKEN}, body, TOKEN)
    code, _, review = post({"advisory": adv, "entries": [entry()], "prepared_from": "reference_labels"})
    assert code == 200 and review["method"] == "manual (prepared from reference labels, approved by Susan)"
    assert "reference labels" in method_label(review["method"]) and "human" not in method_label(review["method"])
    res = handle({"requestContext": {"http": {"method": "POST"}}, "rawPath": "/api/manual", "headers": {"X-Operator-Token": TOKEN},
                  "body": json.dumps({"advisory": adv, "entries": [entry()], "prepared_from": "guess"})}, svc, TOKEN)
    assert res["statusCode"] == 400
    assert svc.review(review["publish_id"])["status"] == "draft"  # prepared, never published
