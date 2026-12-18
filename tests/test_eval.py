"""Eval harness tests on synthetic extraction outputs and labels (fictional graph from conftest)."""

import json
from pathlib import Path

import pytest

from eval import run_eval
from eval.run_eval import evaluate, load_labels

FIXTURES = Path(__file__).parent / "fixtures"
EV = "SYNTHETIC evidence sentence."


def mention(**kw) -> dict:
    """An accepted mention as it appears in out/extract/<id>.json."""
    base = {"flags": [], "kind": "point", "from": None, "to": None, "place": None, "direction_hint": None,
            "road": None, "status": "closed", "restriction": None, "time_window": None,
            "duration_text": None, "time_text": None, "evidence": EV}
    base.update(kw)
    return base


def run(advisory_id: str, accepted: list[dict], rejected: list[str] = (), language: str = "en") -> dict:
    """A synthetic extraction run."""
    return {"advisory_id": advisory_id, "language": language, "review_status": "confirmed", "accepted": accepted,
            "rejected": [{"reason": r, "detail": "", "mention": None, "raw": None} for r in rejected]}


def label(edge: str, status: str, restriction: dict = None) -> dict:
    """One expected edge."""
    return {"edge": edge, "status": status, "restriction": restriction}


def labels_from(network, rows: list[dict], tmp_path: Path) -> dict:
    """Write rows to a labels.jsonl and load them back through the real loader."""
    path = tmp_path / "labels.jsonl"
    path.write_text("\n".join(json.dumps(r) for r in rows) + "\n", encoding="utf-8")
    return load_labels(path, network)


SPAN_O_C = mention(kind="span", **{"from": "Origin"}, to="Charlie")


def test_perfect_prediction(network, aliases, tmp_path):
    labels = labels_from(network, [{"advisory_id": "a1", "expected": [
        label("O__A", "CLOSED"), label("A__B", "CLOSED"), label("B__C", "CLOSED")]}], tmp_path)
    report = evaluate(labels, {"a1": run("a1", [SPAN_O_C])}, network, aliases)
    status = report["stated"]["status"]
    assert (status["precision"], status["recall"]) == (1.0, 1.0) and report["stated"]["misses"] == []


def test_wrong_missing_and_extra_edges_are_listed(network, aliases, tmp_path):
    labels = labels_from(network, [{"advisory_id": "a1", "expected": [
        label("O__A", "CLOSED"), label("A__B", "RESTRICTED"), label("C__D", "CLOSED")]}], tmp_path)
    report = evaluate(labels, {"a1": run("a1", [SPAN_O_C])}, network, aliases)
    status = report["stated"]["status"]
    assert (status["tp"], status["predicted"], status["expected"]) == (1, 3, 3)
    kinds = sorted((m["edge"], m["type"]) for m in report["stated"]["misses"])
    assert kinds == [("A__B", "wrong_status"), ("B__C", "extra"), ("C__D", "missed")]
    assert all(m["evidence"] == EV for m in report["stated"]["misses"] if m["type"] != "missed")


def test_restriction_is_scored_separately(network, aliases, tmp_path):
    labels = labels_from(network, [{"advisory_id": "a1", "expected": [
        label("B__C", "RESTRICTED", {"vehicle": "4x4_chains", "one_way": None})]}], tmp_path)
    predicted = mention(kind="point", place="Test Tunnel", status="restricted", restriction={"vehicle": "4x4"})
    report = evaluate(labels, {"a1": run("a1", [predicted])}, network, aliases)
    assert report["stated"]["status"]["tp"] == 1
    assert report["stated"]["restriction"] == {"tp": 0, "predicted": 1, "expected": 1, "precision": 0.0, "recall": 0.0}
    assert report["stated"]["misses"][0]["type"] == "wrong_restriction"


def test_inferred_claims_only_count_in_with_inferred(network, aliases, tmp_path):
    labels = labels_from(network, [{"advisory_id": "a1", "expected": [
        label("O__A", "NO_CLOSURE_REPORTED"), label("A__B", "NO_CLOSURE_REPORTED"),
        label("B__C", "NO_CLOSURE_REPORTED")]}], tmp_path)
    upto = mention(kind="upto", place="Charlie", status="open")
    report = evaluate(labels, {"a1": run("a1", [upto])}, network, aliases)
    assert report["stated"]["status"]["precision"] == 1.0
    assert report["with_inferred"]["status"]["predicted"] > 3
    assert report["with_inferred"]["status"]["precision"] < 1.0
    assert report["rates"]["inferred_claim_rate"] > 0


def test_stated_claim_beats_inferred_and_warning_wins(network, aliases, tmp_path):
    labels = labels_from(network, [{"advisory_id": "a1", "expected": [label("C__D", "CLOSED")]}], tmp_path)
    upto = mention(kind="upto", place="Bravo", status="open")  # infers C__D closed
    stated = mention(kind="span", **{"from": "Charlie"}, to="Delta", status="restricted")
    report = evaluate(labels, {"a1": run("a1", [upto, stated])}, network, aliases)
    miss = [m for m in report["with_inferred"]["misses"] if m["edge"] == "C__D"][0]
    assert miss["got"] == "RESTRICTED"  # the stated claim, not the inferred CLOSED


def test_rates(network, aliases):
    runs = {"a1": run("a1", [SPAN_O_C, mention(kind="point", place="Nowhere"), mention(kind="beyond", place="Delta")],
                      rejected=["rejected_evidence", "partial_sentence", "shape", "rejected_evidence"])}
    r = evaluate({}, runs, network, aliases)["rates"]
    assert r["model_mentions"] == 7
    assert r["evidence_rejection_rate"] == round(2 / 7, 4)
    assert r["any_evidence_check_rejection_rate"] == round(3 / 7, 4)
    assert r["unmapped_rate"] == round(1 / 3, 4)
    assert r["open_ended_rate"] == round(1 / 3, 4)
    assert r["multi_claim_rate"] == 0.0


def test_multi_claim_rate(network, aliases):
    flagged = mention(kind="point", place="Test Tunnel", flags=["multi_claim"])
    runs = {"a1": run("a1", [flagged, SPAN_O_C, mention(kind="point", place="Test Tunnel")])}
    assert evaluate({}, runs, network, aliases)["rates"]["multi_claim_rate"] == round(1 / 3, 4)
    assert evaluate({}, {}, network, aliases)["rates"]["multi_claim_rate"] is None


def test_breakdowns_by_language_and_kind(network, aliases, tmp_path):
    labels = labels_from(network, [
        {"advisory_id": "en1", "expected": [label("B__C", "CLOSED")]},
        {"advisory_id": "hi1", "expected": [label("B__E", "CLOSED")]}], tmp_path)
    runs = {"en1": run("en1", [mention(kind="point", place="Test Tunnel")]),
            "hi1": run("hi1", [mention(kind="road", road="Road Two", status="open")], language="hi")}
    stated = evaluate(labels, runs, network, aliases)["stated"]
    assert stated["status_by_language"]["en"]["precision"] == 1.0
    assert stated["status_by_language"]["hi"]["precision"] == 0.0
    assert stated["status_precision_by_kind"]["point"]["tp"] == 1
    assert stated["status_precision_by_kind"]["road"]["tp"] == 0


def test_no_labels_gives_null_metrics_not_zero(network, aliases):
    report = evaluate({}, {}, network, aliases)
    assert report["stated"]["status"]["precision"] is None
    assert report["rates"]["evidence_rejection_rate"] is None


def test_labelled_advisory_without_extraction_counts_as_missed(network, aliases, tmp_path):
    labels = labels_from(network, [{"advisory_id": "a1", "expected": [label("O__A", "CLOSED")]}], tmp_path)
    report = evaluate(labels, {"x9": run("x9", [])}, network, aliases)
    assert report["labelled_without_extraction"] == ["a1"]
    assert report["extracted_without_label"] == ["x9"]
    assert report["stated"]["status"]["recall"] == 0.0


@pytest.mark.parametrize("row, message", [
    ({"advisory_id": "a", "expected": [label("NOPE", "CLOSED")]}, "unknown edge"),
    ({"advisory_id": "a", "expected": [label("O__A", "OPEN")]}, "unknown status"),
])
def test_label_typos_are_errors(network, tmp_path, row, message):
    with pytest.raises(ValueError, match=message):
        labels_from(network, [row], tmp_path)


def test_duplicate_label_is_an_error(network, tmp_path):
    row = {"advisory_id": "a", "expected": []}
    with pytest.raises(ValueError, match="twice"):
        labels_from(network, [row, row], tmp_path)


def test_cli_without_real_network_exits_cleanly(tmp_path, capsys):
    code = run_eval.main(["--network", str(tmp_path / "missing.json"), "--aliases", str(tmp_path / "a.json")])
    assert code == 2 and "map check" in capsys.readouterr().err


def test_cli_end_to_end_with_empty_labels(tmp_path, capsys):
    extract_dir = tmp_path / "extract"
    extract_dir.mkdir()
    (extract_dir / "a1.json").write_text(json.dumps(run("a1", [SPAN_O_C], ["rejected_evidence"])), encoding="utf-8")
    (tmp_path / "labels.jsonl").write_text("", encoding="utf-8")
    out = tmp_path / "report.json"
    code = run_eval.main(["--labels", str(tmp_path / "labels.jsonl"), "--extract-dir", str(extract_dir),
                          "--network", str(FIXTURES / "synthetic_network.json"),
                          "--aliases", str(FIXTURES / "synthetic_aliases.json"), "--out", str(out)])
    assert code == 0
    assert json.loads(out.read_text(encoding="utf-8"))["rates"]["evidence_rejection_rate"] == 0.5
    assert "No labels yet" in capsys.readouterr().out


def test_dry_run_output_feeds_eval(network, aliases, tmp_path):
    """The extract --dry-run output format is exactly what eval reads."""
    from src.extract import extract
    out = tmp_path / "extract"
    extract.main(["--dry-run", "--response", str(FIXTURES / "response_synthetic.json"), "--out", str(out),
                  str(FIXTURES / "advisory_synthetic.json")])
    runs = run_eval.load_extractions(out)
    report = evaluate({}, runs, network, aliases)
    assert report["rates"]["model_mentions"] == 3 and report["rates"]["evidence_rejection_rate"] == round(1 / 3, 4)


def test_eval_ignores_advisories_not_confirmed_by_a_human(tmp_path):
    out = tmp_path / "extract"
    out.mkdir()
    (out / "a1.json").write_text(json.dumps(run("a1", [])), encoding="utf-8")
    (out / "a2.json").write_text(json.dumps({**run("a2", []), "review_status": "pending_human"}), encoding="utf-8")
    (out / "a3.json").write_text(json.dumps({k: v for k, v in run("a3", []).items() if k != "review_status"}),
                                 encoding="utf-8")
    assert list(run_eval.load_extractions(out)) == ["a1"]


def test_non_blind_labels_are_skipped(network, tmp_path):
    edge = next(iter(network.edges))
    rows = [{"advisory_id": "blind", "blind": True, "expected": [label(edge, "CLOSED")]},
            {"advisory_id": "seen_drafts", "blind": False, "expected": [label(edge, "CLOSED")]},
            {"advisory_id": "hand_written", "expected": [label(edge, "CLOSED")]}]
    assert set(labels_from(network, rows, tmp_path)) == {"blind", "hand_written"}
