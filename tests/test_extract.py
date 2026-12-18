"""Tests for the extraction script that need no AWS. Fixtures are synthetic."""

import json
from pathlib import Path

import anthropic
import httpx2 as httpx  # the HTTP library anthropic 2.x is built on
import pytest

from src.extract import extract

FIXTURES = Path(__file__).parent / "fixtures"
ADVISORY = FIXTURES / "advisory_synthetic.json"
RESPONSE = FIXTURES / "response_synthetic.json"


def test_default_model_is_haiku_5_5():
    assert extract.DEFAULT_MODEL == "anthropic.claude-haiku-5-5"


def test_dry_run_end_to_end(tmp_path, capsys):
    code = extract.main(["--dry-run", "--response", str(RESPONSE), "--out", str(tmp_path), str(ADVISORY)])
    assert code == 0
    result = json.loads((tmp_path / "synthetic_test_01.json").read_text(encoding="utf-8"))
    assert result["dry_run"] is True and result["language"] == "en"
    assert [m["place"] or m["from"] for m in result["accepted"]] == ["Alpha", "Bravo"]
    assert [r["reason"] for r in result["rejected"]] == ["rejected_evidence"]  # the invented Delta sentence
    assert not (tmp_path / "calls.jsonl").exists()  # dry runs make no calls and log none
    assert "accepted: 2" in capsys.readouterr().out


def test_dry_run_uses_saved_raw_response_by_default(tmp_path):
    (tmp_path / "raw").mkdir()
    (tmp_path / "raw" / "synthetic_test_01.json").write_text(RESPONSE.read_text(encoding="utf-8"), encoding="utf-8")
    assert extract.main(["--dry-run", "--out", str(tmp_path), str(ADVISORY)]) == 0


def test_dry_run_missing_response_fails_cleanly(tmp_path, capsys):
    assert extract.main(["--dry-run", "--out", str(tmp_path), str(ADVISORY)]) == 1
    assert "no saved response" in capsys.readouterr().err


def test_dry_run_with_malformed_response_fails_cleanly(tmp_path, capsys):
    bad = tmp_path / "bad.json"
    bad.write_text('{"mentions": [', encoding="utf-8")
    assert extract.main(["--dry-run", "--response", str(bad), "--out", str(tmp_path), str(ADVISORY)]) == 1
    assert "not valid JSON" in capsys.readouterr().err


def test_template_files_are_skipped():
    assert extract.advisory_paths(["data/advisories/_template.json", "x.json"]) == [Path("x.json")]


def test_response_flag_requires_dry_run():
    with pytest.raises(SystemExit):
        extract.parse_args(["--response", str(RESPONSE), str(ADVISORY)])


def test_advisory_without_timezone_is_rejected(tmp_path):
    data = json.loads(ADVISORY.read_text(encoding="utf-8"))
    data["published_at"] = "2000-01-01T09:30:00"
    path = tmp_path / "a.json"
    path.write_text(json.dumps(data), encoding="utf-8")
    with pytest.raises(ValueError, match="timezone"):
        extract.load_advisory(path)


def _api_error(cls, status: int):
    request = httpx.Request("POST", "https://example.invalid")
    return cls("denied", response=httpx.Response(status, request=request), body=None)


def test_missing_model_access_gives_a_clear_message():
    for cls, status in ((anthropic.PermissionDeniedError, 403), (anthropic.NotFoundError, 404)):
        msg = extract.access_error_message(_api_error(cls, status), "anthropic.x", "ap-south-1")
        assert "Model access" in msg and "anthropic.x" in msg and "ap-south-1" in msg


def test_unrelated_errors_are_not_rewritten():
    assert extract.access_error_message(ValueError("x"), "m", "r") is None


def test_cost_is_null_without_prices_and_computed_with_them(monkeypatch):
    usage = {"input_tokens": 2_000_000, "output_tokens": 1_000_000}
    monkeypatch.delenv("SNOWBOUND_PRICE_INPUT_PER_MTOK", raising=False)
    monkeypatch.delenv("SNOWBOUND_PRICE_OUTPUT_PER_MTOK", raising=False)
    assert extract.cost_usd(usage) is None
    monkeypatch.setenv("SNOWBOUND_PRICE_INPUT_PER_MTOK", "1.5")  # test values, not real prices
    monkeypatch.setenv("SNOWBOUND_PRICE_OUTPUT_PER_MTOK", "2")
    assert extract.cost_usd(usage) == pytest.approx(5.0)


def test_call_log_appends_one_line_per_call(tmp_path):
    call = extract.ModelCall("{}", "m", {"input_tokens": 10, "output_tokens": 5})
    extract.log_call("a1", call, tmp_path)
    extract.log_call("a2", call, tmp_path)
    lines = (tmp_path / "calls.jsonl").read_text(encoding="utf-8").splitlines()
    assert [json.loads(line)["advisory_id"] for line in lines] == ["a1", "a2"]


def test_cli_skips_pending_advisories_unless_asked(tmp_path, capsys):
    data = json.loads((FIXTURES / "advisory_synthetic.json").read_text(encoding="utf-8"))
    data["review_status"] = "pending_human"
    pending = tmp_path / "pending.json"
    pending.write_text(json.dumps(data, ensure_ascii=False), encoding="utf-8")
    out = tmp_path / "out"
    args = ["--dry-run", "--response", str(FIXTURES / "response_synthetic.json"), "--out", str(out), str(pending)]
    assert extract.main(args) == 0
    assert "review_status=pending_human" in capsys.readouterr().out and not list(out.glob("*.json"))
    assert extract.main(args + ["--include-pending"]) == 0
    assert len(list(out.glob("*.json"))) == 1


# --- cache and fallback (no AWS: call_one is replaced) -----------------------------------------

def _advisory():
    return extract.load_advisory(ADVISORY)


def test_same_request_is_never_sent_twice(tmp_path, monkeypatch):
    calls = []

    def fake(advisory, model, region):
        calls.append(model)
        return extract.ModelCall('{"mentions": []}', model, {"input_tokens": 3, "output_tokens": 2})

    monkeypatch.setattr(extract, "call_one", fake)
    monkeypatch.delenv("SNOWBOUND_MODEL_ID", raising=False)
    first = extract.call_model(_advisory(), cache_dir=tmp_path)
    second = extract.call_model(_advisory(), cache_dir=tmp_path)
    assert calls == [extract.DEFAULT_MODEL]
    assert not first.cached and second.cached and second.raw_text == first.raw_text


def test_falls_back_when_main_model_is_refused(tmp_path, monkeypatch):
    def fake(advisory, model, region):
        if model == "main":
            raise extract.ModelAccessError("no access")
        return extract.ModelCall('{"mentions": []}', model, {})

    monkeypatch.setattr(extract, "call_one", fake)
    monkeypatch.setenv("SNOWBOUND_MODEL_ID", "main")
    monkeypatch.setenv("SNOWBOUND_FALLBACK_MODEL_ID", "backup")
    assert extract.call_model(_advisory(), cache_dir=tmp_path).model == "backup"


def test_no_fallback_for_other_errors(tmp_path, monkeypatch):
    def fake(advisory, model, region):
        raise extract.ExtractionError("cut off")

    monkeypatch.setattr(extract, "call_one", fake)
    monkeypatch.setenv("SNOWBOUND_MODEL_ID", "main")
    with pytest.raises(extract.ExtractionError, match="cut off"):
        extract.call_model(_advisory(), cache_dir=tmp_path)


def test_fallback_can_be_disabled(tmp_path, monkeypatch):
    def fake(advisory, model, region):
        raise extract.ModelAccessError("no access")

    monkeypatch.setattr(extract, "call_one", fake)
    monkeypatch.setenv("SNOWBOUND_MODEL_ID", "main")
    monkeypatch.setenv("SNOWBOUND_FALLBACK_MODEL_ID", "")
    with pytest.raises(extract.ModelAccessError):
        extract.call_model(_advisory(), cache_dir=tmp_path)


def test_cache_key_changes_with_model_and_text():
    a = _advisory()
    assert extract.request_key("m1", a) != extract.request_key("m2", a)
    assert extract.request_key("m1", a) != extract.request_key("m1", a.model_copy(update={"raw_text": "x" * 20}))


@pytest.mark.parametrize("text, expected", [
    ('{"mentions": []}', '{"mentions": []}'),
    ('```json\n{"mentions": []}\n```', '{"mentions": []}'),
    ('```\n{"mentions": []}```', '{"mentions": []}'),
])
def test_strip_code_fence(text, expected):
    assert extract.strip_code_fence(text) == expected


def test_nova_ids_route_to_converse(monkeypatch):
    seen = []
    monkeypatch.setattr(extract, "call_nova", lambda a, m, r: seen.append(("nova", m)))
    monkeypatch.setattr(extract, "call_claude", lambda a, m, r: seen.append(("claude", m)))
    for model in ("apac.amazon.nova-lite-v1:0", "amazon.nova-lite-v1:0", "anthropic.claude-haiku-5-5"):
        extract.call_one(_advisory(), model, "ap-south-1")
    assert [k for k, _ in seen] == ["nova", "nova", "claude"]
