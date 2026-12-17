"""Parse a raw model response into mentions, tolerating bad items but not a bad response.

Live calls use structured outputs, so problems here mostly come from replayed or hand-edited files.
- Empty text, invalid JSON, or a top level that is not {"mentions": [...]} -> ExtractionError.
- An individual mention that breaks the schema (missing field, unknown field, bad enum) -> it is
  returned as a "schema" rejection; the other mentions still go through.
"""

import json
from typing import Any

from pydantic import ValidationError

from src.extract.schema import Mention
from src.extract.validate import Rejection


class ExtractionError(RuntimeError):
    """The model did not return a usable extraction (refusal, truncation, empty or bad JSON)."""


def _load_top_level(text: str) -> list[Any]:
    """Return the raw mentions list, or raise ExtractionError."""
    if not text or not text.strip():
        raise ExtractionError("empty model response")
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise ExtractionError(f"model response is not valid JSON: {exc}") from exc
    if not isinstance(data, dict) or set(data) != {"mentions"} or not isinstance(data["mentions"], list):
        raise ExtractionError('model response must be exactly {"mentions": [...]}')
    return data["mentions"]


def parse_model_output(text: str) -> tuple[list[Mention], list[Rejection]]:
    """Parse response text into (mentions, schema rejections)."""
    mentions: list[Mention] = []
    rejected: list[Rejection] = []
    for item in _load_top_level(text):
        if not isinstance(item, dict):
            rejected.append(Rejection("schema", "mention is not a JSON object", raw={"value": item}))
            continue
        try:
            mentions.append(Mention.model_validate(item))
        except ValidationError as exc:
            detail = "; ".join(f"{'.'.join(map(str, e['loc']))}: {e['msg']}" for e in exc.errors())
            rejected.append(Rejection("schema", detail, raw=item))
    return mentions, rejected
