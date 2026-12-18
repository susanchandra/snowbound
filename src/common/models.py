"""Shared data models."""

from datetime import datetime
from typing import Literal, Optional

from pydantic import BaseModel, field_validator

SourceType = Literal["police_post", "district_admin", "pwd", "bro", "news_report"]
Language = Literal["en", "hi", "mixed"]
ReviewStatus = Literal["pending_human", "double_verified", "confirmed"]
REVIEWED: tuple[str, ...] = ("double_verified", "confirmed")  # statuses that may be extracted and evaluated


class Advisory(BaseModel):
    """One real advisory, as collected by a human (CLAUDE.md section 3)."""

    id: str
    source_type: SourceType
    publisher: str
    source_url: str
    published_at: datetime
    language: Language
    raw_text: str
    image_path: Optional[str] = None
    collected_by: str
    notes: str = ""
    review_status: ReviewStatus = "pending_human"  # double_verified: two independent transcriptions agree (README); confirmed: a human checked it

    model_config = {"extra": "forbid"}

    @field_validator("published_at")
    @classmethod
    def must_have_timezone(cls, value: datetime) -> datetime:
        """A publish time without a timezone is ambiguous; require one (e.g. +05:30)."""
        if value.tzinfo is None:
            raise ValueError("published_at needs a timezone offset, e.g. 2026-12-05T09:30:00+05:30")
        return value

    @field_validator("id", "publisher", "raw_text", "collected_by")
    @classmethod
    def must_not_be_blank(cls, value: str) -> str:
        """Required text fields must contain something."""
        if not value.strip():
            raise ValueError("must not be empty")
        return value
