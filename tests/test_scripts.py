"""Tests for the check-page diff and the confirm script (synthetic text only)."""

import json

from scripts import confirm
from scripts.check_page import word_diff


def test_word_diff_identical_text_has_no_marks():
    assert word_diff("Alpha to Bravo closed", "Alpha to Bravo closed") == "Alpha to Bravo closed"


def test_word_diff_marks_changed_word():
    out = word_diff("Alpha to Bravo closed.", "Alpha to Bravo closed")
    assert "<del>closed.</del>" in out and "<ins>closed</ins>" in out


def test_word_diff_escapes_html():
    assert "&lt;b&gt;" in word_diff("<b>", "<b>")


def test_confirm_sets_only_review_status(tmp_path, monkeypatch):
    path = tmp_path / "syn.json"
    path.write_text(json.dumps({"id": "syn", "raw_text": "अल्फा", "review_status": "pending_human"}), encoding="utf-8")
    monkeypatch.setattr(confirm, "ADVISORIES", tmp_path)
    confirm.confirm("syn")
    assert json.loads(path.read_text(encoding="utf-8")) == {"id": "syn", "raw_text": "अल्फा", "review_status": "confirmed"}


def test_label_merge_replaces_same_advisory_only():
    import json
    from scripts.label_page import merge_label
    lines = [json.dumps({"advisory_id": "a", "expected": []}), json.dumps({"advisory_id": "b", "expected": []})]
    out = merge_label(lines, {"advisory_id": "a", "expected": [{"edge": "X"}]})
    assert [json.loads(l)["advisory_id"] for l in out] == ["b", "a"]
    assert json.loads(out[1])["expected"] == [{"edge": "X"}]


def test_label_validation_rejects_unknown_edges_and_cleans_empty_restrictions():
    import pytest
    from scripts.label_page import validate_row
    row = validate_row({"advisory_id": "a", "expected": [
        {"edge": "E1", "status": "CLOSED", "restriction": {"vehicle": None, "one_way": None}}]}, {"E1"})
    assert row["expected"][0]["restriction"] is None and row["labelled_by"] == "susan"
    with pytest.raises(ValueError):
        validate_row({"advisory_id": "a", "expected": [{"edge": "NOPE", "status": "CLOSED"}]}, {"E1"})
    with pytest.raises(ValueError):
        validate_row({"advisory_id": "a", "expected": [{"edge": "E1", "status": "OPEN"}]}, {"E1"})


def test_label_page_never_reads_model_output():
    from pathlib import Path
    source = Path(__file__).parent.parent.joinpath("scripts", "label_page.py").read_text(encoding="utf-8")
    assert "out/extract" not in source.replace("(out/extract)", "") and "extract" not in source.split("PAGE =")[1]


def test_label_edges_are_in_corridor_order():
    import json
    from pathlib import Path
    from scripts.label_page import ordered_edges
    net = json.loads(Path(__file__).parent.parent.joinpath("data", "network.json").read_text(encoding="utf-8"))
    ids = [e["id"] for e in ordered_edges(net)]
    assert ids[0] == "MANALI__PALCHAN" and ids.index("ATSP__ATNP") < ids.index("DARCHA__ZINGZINGBAR")


def test_transcription_check_one_way_line_match():
    from scripts.transcribe_check import line_diffs
    model = "HEADER\nRohtang to Gramphu- Closed\nGramphu to ATR North Portal- Open 4x4 Vehicle\nCopy to: SP"
    assert line_diffs("Rohtang to Gramphu- Closed\nGramphu to ATR North Portal- Open 4x4 Vehicle", model) == []
    d = line_diffs("Rohtang to Gramphoo- Closed", model)
    assert len(d) == 1 and "Gramphu" in d[0]["diff"]
    assert line_diffs("Sissu to Darcha closed", model)[0]["diff"]


def test_eval_counts_double_verified_advisories(tmp_path):
    import json
    from eval.run_eval import load_extractions
    for i, status in enumerate(["double_verified", "confirmed", "pending_human"]):
        (tmp_path / f"a{i}.json").write_text(json.dumps({"advisory_id": f"a{i}", "review_status": status}), encoding="utf-8")
    assert sorted(load_extractions(tmp_path)) == ["a0", "a1"]


def test_draft_changes_counts_edits_additions_and_removals():
    from scripts.label_page import draft_changes
    d = [{"edge": "A", "status": "CLOSED"}, {"edge": "B", "status": "RESTRICTED", "restriction": {"vehicle": "4x4"}}]
    assert draft_changes(d, d) == 0
    f = [{"edge": "A", "status": "CLOSED"}, {"edge": "B", "status": "RESTRICTED", "restriction": None},
         {"edge": "C", "status": "CLOSED"}]
    assert draft_changes(d, f) == 2
    assert draft_changes(d, []) == 2


def _label_root(tmp_path):
    import shutil
    from pathlib import Path
    real = Path(__file__).resolve().parent.parent
    (tmp_path / "data").mkdir(); (tmp_path / "eval").mkdir()
    shutil.copy(real / "data" / "network.json", tmp_path / "data" / "network.json")
    shutil.copytree(real / "data" / "advisories", tmp_path / "data" / "advisories")
    shutil.copy(real / "eval" / "labels.draft.jsonl", tmp_path / "eval" / "labels.draft.jsonl")
    return tmp_path


def test_label_page_blind_by_default_hides_drafts_completely(tmp_path):
    from scripts.label_page import App
    app = App(_label_root(tmp_path))
    assert app.blind and app.drafts() == {}
    page = app.page()
    assert "draftnote" not in page.split("<script")[0] and "Draft by Claude" not in page
    assert "claude-opus-5.5 draft" not in page and '"drafts": {}' in page
    aid = next(iter(json.loads(l)["advisory_id"] for l in (tmp_path / "eval" / "labels.draft.jsonl").open(encoding="utf-8")))
    row = app.save({"advisory_id": aid, "expected": [], "from_draft": True})
    assert row["blind"] is True and row["labelled_by"] == "susan" and "changed_from_draft" not in row


def test_label_page_not_blind_marks_rows(tmp_path):
    from scripts.label_page import App
    app = App(_label_root(tmp_path), blind=False)
    assert app.drafts() and "Draft by Claude" in app.page()
    aid = next(iter(app.drafts()))
    assert app.save({"advisory_id": aid, "expected": [], "from_draft": True})["blind"] is False
