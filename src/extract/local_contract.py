"""Prompt and schema for LOCAL models only (tier 2: Strands + Ollama). Bedrock models never see this.

Why (eval/RESULTS.md, attempt 2): qwen2.5:7b found the right sentences but left from/to/place,
restriction and duration empty. Two changes, local path only:
1. One short worked example, with synthetic places (Delta, Echo, Foxtrot, Golf). The test advisory
   uses Alpha/Bravo/Charlie, so the example never contains the test's answers.
2. A stricter schema for constrained decoding: span must have from and to, point/beyond/upto must
   have a place. The answer is converted back to the normal contract (src/extract/schema.py), and then
   checked by exactly the same code as every other model's answer.
"""

from typing import Literal, Optional, Union

from pydantic import BaseModel, Field

from src.extract.prompt import SYSTEM_PROMPT
from src.extract.schema import ExtractionResult, MentionStatus, Restriction

LOCAL_EXAMPLE = """
Worked example (synthetic places, not a real advisory). For this text:
  Road closed beyond Delta for the winter season.
  Echo to Foxtrot open for 4x4 vehicles only.
  Golf bridge closed today.
the answer is:
{"mentions": [
  {"kind": "beyond", "place": "Delta", "direction_hint": null, "road": null, "status": "closed",
   "restriction": null, "time_window": null, "duration_text": "for the winter season", "time_text": null,
   "evidence": "Road closed beyond Delta for the winter season."},
  {"kind": "span", "from": "Echo", "to": "Foxtrot", "direction_hint": null, "road": null, "status": "open",
   "restriction": {"vehicle": "4x4", "one_way": null, "other": null}, "time_window": null,
   "duration_text": null, "time_text": null, "evidence": "Echo to Foxtrot open for 4x4 vehicles only."},
  {"kind": "point", "place": "Golf bridge", "direction_hint": null, "road": null, "status": "closed",
   "restriction": null, "time_window": null, "duration_text": null, "time_text": "today",
   "evidence": "Golf bridge closed today."}
]}
Always fill the place fields, and fill restriction and duration_text whenever the sentence states them.
"""

LOCAL_SYSTEM_PROMPT = SYSTEM_PROMPT + LOCAL_EXAMPLE


class _Common(BaseModel):
    direction_hint: Optional[str] = None
    road: Optional[str] = None
    status: MentionStatus
    restriction: Optional[Restriction] = None
    time_window: Optional[str] = None
    duration_text: Optional[str] = None
    time_text: Optional[str] = None
    evidence: str

    model_config = {"populate_by_name": True, "extra": "forbid"}


class LocalSpan(_Common):
    kind: Literal["span"]
    from_: str = Field(alias="from")
    to: str


class LocalPlace(_Common):
    kind: Literal["point", "beyond", "upto"]
    place: str


class LocalRoad(_Common):
    kind: Literal["road"]


class LocalExtraction(BaseModel):
    """What a local model must return: the same fields, with the place fields required per kind."""

    mentions: list[Union[LocalSpan, LocalPlace, LocalRoad]]

    model_config = {"extra": "forbid"}


def to_contract(result: LocalExtraction) -> ExtractionResult:
    """Back to the normal contract, so the usual validation runs unchanged."""
    return ExtractionResult.model_validate(
        {"mentions": [m.model_dump(by_alias=True) for m in result.mentions]})
