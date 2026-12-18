"""Contingency B call path (Strands Agents + Ollama), with a fake Strands module: no Ollama, no network."""

import json
import sys
import types
from pathlib import Path

import pytest

from src.extract import extract
from src.extract.parse import ExtractionError
from src.extract.local_contract import LOCAL_EXAMPLE, LOCAL_SYSTEM_PROMPT, LocalExtraction
from src.extract.prompt import SYSTEM_PROMPT
from src.extract.schema import ExtractionResult

FIX = Path(__file__).parent / "fixtures"
MODEL = "ollama:qwen3:4b"


def advisory():
    return extract.load_advisory(FIX / "advisory_synthetic.json")


def fake_strands(monkeypatch, behaviour):
    """Install a fake strands.models.ollama.OllamaModel; behaviour(model) -> ExtractionResult or raises."""
    seen = {}

    class OllamaModel:
        def __init__(self, host, **config):
            seen.update(host=host, **config)

        async def structured_output(self, output_model, prompt, system_prompt=None):
            seen.update(output_model=output_model, prompt=prompt, system_prompt=system_prompt)
            yield {"output": behaviour(self)}

    mod = types.ModuleType("strands.models.ollama")
    mod.OllamaModel = OllamaModel
    monkeypatch.setitem(sys.modules, "strands", types.ModuleType("strands"))
    monkeypatch.setitem(sys.modules, "strands.models", types.ModuleType("strands.models"))
    monkeypatch.setitem(sys.modules, "strands.models.ollama", mod)
    return seen


def synthetic_result() -> LocalExtraction:
    """The shared synthetic response in the local shape: a kind's unused place fields are absent, not null."""
    raw = json.loads((FIX / "response_synthetic.json").read_text(encoding="utf-8"))
    mentions = raw["mentions"] if isinstance(raw, dict) else raw
    unused = {"span": ("place",), "point": ("from", "to"), "beyond": ("from", "to"), "upto": ("from", "to"),
              "road": ("from", "to", "place")}
    return LocalExtraction.model_validate({"mentions": [
        {k: v for k, v in m.items() if not (k in unused[m["kind"]] and v is None)} for m in mentions]})


def test_local_model_routes_through_strands_with_the_local_prompt_and_schema(monkeypatch):
    seen = fake_strands(monkeypatch, lambda m: synthetic_result())
    call = extract.call_one(advisory(), MODEL, "ap-south-1")
    assert seen["model_id"] == "qwen3:4b" and seen["output_model"] is LocalExtraction
    # The Claude prompt, unchanged, plus the worked example: nothing else differs.
    assert seen["system_prompt"] == SYSTEM_PROMPT + LOCAL_EXAMPLE and seen["additional_args"] == {"think": False}
    assert seen["prompt"][0]["content"][0]["text"] == extract.advisory_message(advisory())
    assert call.model == MODEL and call.usage == {"input_tokens": 0, "output_tokens": 0}
    assert '"from"' in call.raw_text and '"from_"' not in call.raw_text  # contract field names, not Python ones


def test_local_output_goes_through_the_same_validation(monkeypatch):
    fake_strands(monkeypatch, lambda m: synthetic_result())
    run = extract.run_from_text(advisory(), extract.call_one(advisory(), MODEL, "r"), dry_run=False)
    # The fixture includes an invented sentence: the evidence check must still reject it.
    assert run.accepted and any(r.reason == "rejected_evidence" for r in run.rejected)


def test_ollama_not_running_is_a_model_access_error(monkeypatch):
    def refuse(m):
        raise ConnectionError("connection refused")
    fake_strands(monkeypatch, refuse)
    with pytest.raises(extract.ModelAccessError, match="ollama serve"):
        extract.call_one(advisory(), MODEL, "r")


def test_model_not_pulled_is_a_model_access_error(monkeypatch):
    def missing(m):
        raise RuntimeError("model 'qwen3:4b' not found")
    fake_strands(monkeypatch, missing)
    with pytest.raises(extract.ModelAccessError, match="ollama pull qwen3:4b"):
        extract.call_one(advisory(), MODEL, "r")


def test_bad_local_output_is_an_extraction_error(monkeypatch):
    def garbage(m):
        raise ValueError("Failed to parse or load content into model")
    fake_strands(monkeypatch, garbage)
    with pytest.raises(ExtractionError):
        extract.call_one(advisory(), MODEL, "r")


def test_local_answers_are_cached_under_their_own_model_key(monkeypatch, tmp_path):
    calls = []
    fake_strands(monkeypatch, lambda m: calls.append(1) or synthetic_result())
    monkeypatch.setenv("SNOWBOUND_MODEL_ID", MODEL)
    monkeypatch.setenv("SNOWBOUND_FALLBACK_MODEL_ID", "")
    first = extract.call_model(advisory(), cache_dir=tmp_path)
    second = extract.call_model(advisory(), cache_dir=tmp_path)
    assert calls == [1] and second.cached and second.raw_text == first.raw_text
    assert extract.request_key(MODEL, advisory()) != extract.request_key("apac.amazon.nova-lite-v1:0", advisory())


def test_without_strands_installed_it_is_a_model_access_error(monkeypatch):
    # On Lambda the local model is never available: must degrade to the 503 "Model unavailable" path.
    monkeypatch.setitem(sys.modules, "strands.models.ollama", None)
    with pytest.raises(extract.ModelAccessError, match="not available here"):
        extract.call_one(advisory(), MODEL, "r")


# --- local-only contract (attempt 3) ----------------------------------------------------------------

def test_local_schema_requires_place_fields_per_kind():
    ok = {"status": "closed", "evidence": "x"}
    for bad in ({"kind": "span", "from": "A"}, {"kind": "span", "to": "B"}, {"kind": "beyond"},
                {"kind": "point", "from": "A", "to": "B"}, {"kind": "upto", "place": None}):
        with pytest.raises(Exception):
            LocalExtraction.model_validate({"mentions": [{**ok, **bad}]})
    good = LocalExtraction.model_validate({"mentions": [{**ok, "kind": "span", "from": "A", "to": "B"},
                                                        {**ok, "kind": "beyond", "place": "C"}, {**ok, "kind": "road"}]})
    schema = LocalExtraction.model_json_schema()
    assert any(set(d.get("required", [])) >= {"from", "to"} for d in schema["$defs"].values())  # by alias, for Ollama
    from src.extract.local_contract import to_contract
    out = to_contract(good)
    assert isinstance(out, ExtractionResult) and out.mentions[0].from_ == "A" and out.mentions[1].place == "C"


def test_local_example_does_not_contain_the_test_answers():
    """The worked example must not leak the synthetic test advisory's places or sentences."""
    text = advisory().raw_text
    for name in ("Alpha", "Bravo", "Charlie"):
        assert name in text and name not in LOCAL_EXAMPLE
    assert not any(line.strip() and line.strip() in LOCAL_EXAMPLE for line in text.splitlines())


def test_bedrock_prompt_and_cache_keys_are_unchanged():
    """The local contract must not touch the Claude/Nova path: same prompt object, same cache key recipe."""
    import hashlib
    a = advisory()
    payload = json.dumps(["apac.amazon.nova-lite-v1:0", SYSTEM_PROMPT, extract.advisory_message(a),
                          ExtractionResult.model_json_schema()], ensure_ascii=False, sort_keys=True)
    assert extract.request_key("apac.amazon.nova-lite-v1:0", a) == hashlib.sha256(payload.encode()).hexdigest()
    assert LOCAL_EXAMPLE not in SYSTEM_PROMPT and LOCAL_SYSTEM_PROMPT.startswith(SYSTEM_PROMPT)
