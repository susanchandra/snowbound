"""The extraction contract (CLAUDE.md section 5) as Pydantic models.

These models are passed to the model as the structured-output schema, so live responses are always
shaped like this. Unknown fields are forbidden so a hand-edited or replayed response with extra keys
is caught. Whether the *content* is true to the source is checked separately in validate.py.
"""

from typing import Literal, Optional

from pydantic import BaseModel, Field

MentionKind = Literal["span", "point", "beyond", "upto", "road"]
MentionStatus = Literal["closed", "restricted", "open"]
Vehicle = Literal["4x4", "4x4_chains", "emergency_only"]


class Restriction(BaseModel):
    """A restriction stated in the text."""

    vehicle: Optional[Vehicle] = None
    one_way: Optional[bool] = None
    other: Optional[str] = None

    model_config = {"extra": "forbid"}

    def is_empty(self) -> bool:
        """True when no restriction field is actually set."""
        return self.vehicle is None and not self.one_way and not self.other


class Mention(BaseModel):
    """One claim about one stretch of road, as stated in one sentence of an advisory."""

    kind: MentionKind
    from_: Optional[str] = Field(default=None, alias="from")
    to: Optional[str] = None
    place: Optional[str] = None
    direction_hint: Optional[str] = None
    road: Optional[str] = None
    status: MentionStatus
    restriction: Optional[Restriction] = None
    time_window: Optional[str] = None
    duration_text: Optional[str] = None
    time_text: Optional[str] = None
    evidence: str

    model_config = {"populate_by_name": True, "extra": "forbid"}


class ExtractionResult(BaseModel):
    """Top-level object the model returns."""

    mentions: list[Mention]

    model_config = {"extra": "forbid"}
