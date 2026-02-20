"""Pydantic models for SeeClickFix API responses and our scored results."""

from __future__ import annotations

from enum import Enum
from typing import Optional

from pydantic import BaseModel, Field


class SentimentLabel(str, Enum):
    POSITIVE = "positive"
    NEGATIVE = "negative"
    NEUTRAL = "neutral"
    MIXED = "mixed"


# --- SeeClickFix API response models ---


class APIPoint(BaseModel):
    type: str = "Point"
    coordinates: list[float] = Field(default_factory=list)


class APICommenter(BaseModel):
    model_config = {"extra": "ignore"}

    id: Optional[int] = None
    name: Optional[str] = None
    role: Optional[str] = None


class APIComment(BaseModel):
    model_config = {"extra": "ignore"}

    id: Optional[int] = None
    comment: str = ""
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    commenter: Optional[APICommenter] = None


class APIIssue(BaseModel):
    model_config = {"extra": "ignore"}

    id: int
    status: Optional[str] = None
    summary: Optional[str] = None
    description: Optional[str] = None
    lat: Optional[float] = None
    lng: Optional[float] = None
    address: Optional[str] = None
    created_at: Optional[str] = None
    updated_at: Optional[str] = None
    closed_at: Optional[str] = None
    acknowledged_at: Optional[str] = None
    request_type: Optional[dict] = None
    html_url: Optional[str] = None
    comment_count: Optional[int] = None
    reporter: Optional[APICommenter] = None
    point: Optional[APIPoint] = None


# --- API response models (what we return) ---


class SentimentDimension(BaseModel):
    label: SentimentLabel
    confidence: float
    reasoning: str


class EmployeeInfo(BaseModel):
    commenter_id: int
    name_raw: str
    name_parsed: Optional[str] = None
    title_parsed: Optional[str] = None
    department: Optional[str] = None


class CommentInfo(BaseModel):
    id: Optional[int] = None
    comment: str
    created_at: Optional[str] = None
    commenter_name: Optional[str] = None
    commenter_role: Optional[str] = None
    is_auto_generated: bool = False


class ScoreResponse(BaseModel):
    """The full scored result returned to the extension."""
    issue_id: int
    status: Optional[str] = None
    summary: Optional[str] = None
    description: Optional[str] = None
    address: Optional[str] = None
    request_type: Optional[str] = None
    department: Optional[str] = None
    html_url: Optional[str] = None
    created_at: Optional[str] = None
    closed_at: Optional[str] = None
    interaction: SentimentDimension
    outcome: SentimentDimension
    employees: list[EmployeeInfo] = Field(default_factory=list)
    comments: list[CommentInfo] = Field(default_factory=list)
    cached: bool = False
