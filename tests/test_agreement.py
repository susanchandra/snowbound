from eval.agreement import cohen_kappa, report, write_section


def test_kappa_known_values():
    assert cohen_kappa(["A", "A", "B", "B"], ["A", "A", "B", "B"]) == 1.0
    assert cohen_kappa(["A", "B", "A", "B"], ["B", "A", "B", "A"]) == -1.0
    # 2x2 textbook case: po=0.7, pe=0.5 -> 0.4
    a = ["Y"] * 5 + ["N"] * 5
    b = ["Y"] * 4 + ["N"] + ["Y"] * 2 + ["N"] * 3
    assert abs(cohen_kappa(a, b) - 0.4) < 1e-9
    assert cohen_kappa([], []) is None
    assert cohen_kappa(["A", "A"], ["A", "A"]) is None


def test_report_counts_missing_edges_as_none_and_skips_non_blind():
    d = {"x": {"expected": [{"edge": "E1", "status": "CLOSED"}, {"edge": "E2", "status": "RESTRICTED",
                                                                   "restriction": {"vehicle": "4x4"}}]}}
    h = {"x": {"blind": True, "expected": [{"edge": "E1", "status": "CLOSED"},
                                           {"edge": "E3", "status": "CLOSED"}]},
         "y": {"blind": False, "expected": []}}
    text = report(h, {**d, "y": {"expected": []}})
    assert "items: 3" in text and "| status | 1/3 (33.3 %) |" in text
    assert "Not blind, so excluded: y" in text and "| x | E2 | none | RESTRICTED (4x4) |" in text


def test_write_section_replaces_in_place(tmp_path):
    p = tmp_path / "R.md"; p.write_text("# R\n\nintro\n", encoding="utf-8")
    write_section("one", p); write_section("two", p)
    s = p.read_text(encoding="utf-8")
    assert "intro" in s and "two" in s and "one" not in s and s.count("agreement:start") == 1
