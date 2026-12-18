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
