"""Tests for parsing raw model responses. All content is synthetic."""

import json

import pytest

from src.extract.parse import ExtractionError, parse_model_output

GOOD = {"kind": "point", "place": "Alpha", "status": "closed", "evidence": "Alpha is closed today."}


@pytest.mark.parametrize("text", ["", "   \n", "null"])
def test_empty_or_null_response_is_an_error(text):
    with pytest.raises(ExtractionError):
        parse_model_output(text)


def test_malformed_json_is_an_error():
    with pytest.raises(ExtractionError, match="not valid JSON"):
        parse_model_output('{"mentions": [ {"kind": "point", ')


@pytest.mark.parametrize("payload", [[GOOD], {"items": [GOOD]}, {"mentions": GOOD}, {"mentions": [], "note": "x"}])
def test_wrong_top_level_is_an_error(payload):
    with pytest.raises(ExtractionError, match="exactly"):
        parse_model_output(json.dumps(payload))


def test_empty_mentions_list_is_fine():
    assert parse_model_output('{"mentions": []}') == ([], [])


def test_extra_field_on_a_mention_rejects_only_that_mention():
    extra = {**GOOD, "confidence": 0.9}
    mentions, rejected = parse_model_output(json.dumps({"mentions": [GOOD, extra]}))
    assert len(mentions) == 1
    assert rejected[0].reason == "schema" and "confidence" in rejected[0].detail
    assert rejected[0].raw == extra


def test_extra_field_inside_restriction_is_rejected():
    bad = {**GOOD, "status": "restricted", "restriction": {"vehicle": "4x4", "speed": "20"}}
    _, rejected = parse_model_output(json.dumps({"mentions": [bad]}))
    assert rejected[0].reason == "schema"


def test_bad_enum_and_missing_evidence_are_schema_rejections():
    bad_status = {**GOOD, "status": "safe"}
    no_evidence = {k: v for k, v in GOOD.items() if k != "evidence"}
    _, rejected = parse_model_output(json.dumps({"mentions": [bad_status, no_evidence, "text"]}))
    assert [r.reason for r in rejected] == ["schema", "schema", "schema"]
