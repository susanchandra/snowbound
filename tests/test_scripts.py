"""Tests for the check-page diff and the confirm script (synthetic text only)."""

import json

import pytest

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


# --- transcribe_check: model chain with fallback, model-agnostic cache (no AWS) -------------------

def test_transcribe_falls_back_and_caches(tmp_path, monkeypatch):
    from scripts import transcribe_check as tc
    calls = []

    def fake(images, model, region):
        calls.append(model)
        if "claude" in model:
            raise tc.ModelUnavailable(f"{model}: NotFoundError")
        return f"text by {model}", {"input_tokens": 10, "output_tokens": 5}

    monkeypatch.setattr(tc, "transcribe", fake)
    monkeypatch.delenv("SNOWBOUND_VISION_MODEL_ID", raising=False)
    chain, dead = tc.model_chain(), set()
    text, model, usage = tc.cached_or_call([b"img"], chain, dead, "ap-south-1", tmp_path)
    assert model == "apac.amazon.nova-pro-v1:0" and text == "text by apac.amazon.nova-pro-v1:0" and usage
    assert "anthropic.claude-haiku-5-5" in dead
    # Second time: served from the cache, nothing called, even though Claude comes first in the chain.
    calls.clear()
    text2, model2, usage2 = tc.cached_or_call([b"img"], chain, set(), "ap-south-1", tmp_path)
    assert (text2, model2, usage2, calls) == (text, model, None, [])


def test_transcribe_dead_models_are_not_retried_and_none_left_raises(tmp_path, monkeypatch):
    from scripts import transcribe_check as tc
    calls = []

    def refuse(images, model, region):
        calls.append(model)
        raise tc.ModelUnavailable(model)

    monkeypatch.setattr(tc, "transcribe", refuse)
    chain, dead = tc.model_chain(), set()
    with pytest.raises(tc.ModelUnavailable):
        tc.cached_or_call([b"a"], chain, dead, "r", tmp_path)
    with pytest.raises(tc.ModelUnavailable):
        tc.cached_or_call([b"b"], chain, dead, "r", tmp_path)
    assert calls == chain  # each model tried once in the whole run


def test_vision_model_env_goes_first(monkeypatch):
    from scripts import transcribe_check as tc
    monkeypatch.setenv("SNOWBOUND_VISION_MODEL_ID", "apac.amazon.nova-lite-v1:0")
    chain = tc.model_chain()
    assert chain[0] == "apac.amazon.nova-lite-v1:0" and len(chain) == len(set(chain)) == 3


@pytest.mark.parametrize("code, message, expected", [
    ("ValidationException", "Operation not allowed", True),
    ("AccessDeniedException", "You don't have access to the model", True),
    ("ResourceNotFoundException", "Model not found", True),
    ("ValidationException", "Input image too large", False),
    ("ThrottlingException", "Too many requests", False),
])
def test_unavailable_error_classification(code, message, expected):
    from scripts.transcribe_check import unavailable_error
    assert unavailable_error(code, message) is expected


def test_compare_models_choice_rule():
    from scripts.compare_models import SET, choose
    n = len(SET)
    base = {"exit": 0, "advisories": ["x"] * n}
    a = {**base, "model": "a", "evidence_rejection_rate": 0.1, "multi_claim_rate": 0.0, "accepted": 9}
    b = {**base, "model": "b", "evidence_rejection_rate": 0.05, "multi_claim_rate": 0.3, "accepted": 5}
    c = {**base, "model": "c", "evidence_rejection_rate": 0.0, "multi_claim_rate": 0.0, "accepted": 20, "exit": 1}
    assert choose([a, b, c]) == "b"  # c failed an advisory: not eligible
    assert choose([c]) == ""


def test_compare_models_records_choice_for_go_live(tmp_path):
    from scripts.compare_models import record_choice
    state = tmp_path / "go_live.state"
    state.write_text("budgets=done\nextract_fallback=old\nmodel=x\n", encoding="ascii")
    record_choice("apac.amazon.nova-pro-v1:0", state)
    assert state.read_text(encoding="ascii").splitlines() == [
        "budgets=done", "extract_fallback=apac.amazon.nova-pro-v1:0", "model=x"]
