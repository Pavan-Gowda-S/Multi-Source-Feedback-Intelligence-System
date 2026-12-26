"""Canonical data models for the Multi-Source Feedback Intelligence System."""

from __future__ import annotations

from datetime import datetime, timezone
from enum import Enum
from typing import Any, Optional

from pydantic import BaseModel, Field, field_validator


class FeedbackSource(str, Enum):
    """Supported feedback ingestion sources."""

    GOOGLE_PLAY = "Google Play"
    APP_STORE = "App Store"
    SURVEY_CSV = "Survey CSV"


class SentimentLabel(str, Enum):
    """Discrete sentiment classification labels."""

    POSITIVE = "Positive"
    NEUTRAL = "Neutral"
    NEGATIVE = "Negative"


class SeverityTier(str, Enum):
    """Issue severity tiers based on frequency, negativity, and velocity."""

    CRITICAL = "Critical"
    HIGH = "High"
    MEDIUM = "Medium"
    LOW = "Low"


class FeedbackItem(BaseModel):
    """Normalized feedback record across all ingestion sources."""

    id: str
    source: str
    app_or_survey_id: str
    author: str = "Anonymous"
    rating: Optional[float] = Field(default=None, ge=1.0, le=5.0)
    title: str = ""
    content: str
    created_at: datetime
    version: Optional[str] = None
    language: str = "en"
    raw_metadata: dict[str, Any] = Field(default_factory=dict)

    # Enriched analysis fields (populated by analysis pipeline)
    sentiment_label: Optional[str] = None
    sentiment_score: Optional[float] = Field(default=None, ge=-1.0, le=1.0)
    confidence: Optional[float] = Field(default=None, ge=0.0, le=1.0)
    issue_category: Optional[str] = None

    @field_validator("created_at", mode="before")
    @classmethod
    def ensure_utc_datetime(cls, value: Any) -> datetime:
        """Normalize timestamps to timezone-aware UTC datetimes."""
        if isinstance(value, str):
            dt = datetime.fromisoformat(value.replace("Z", "+00:00"))
        elif isinstance(value, datetime):
            dt = value
        else:
            raise ValueError(f"Unsupported datetime value: {value!r}")
        if dt.tzinfo is None:
            return dt.replace(tzinfo=timezone.utc)
        return dt.astimezone(timezone.utc)

    @field_validator("content")
    @classmethod
    def clean_content(cls, value: str) -> str:
        """Strip excess whitespace while preserving non-empty text."""
        return " ".join(str(value).split()).strip()


class FetchResult(BaseModel):
    """Result envelope returned by every fetcher with diagnostics."""

    source: str
    items: list[FeedbackItem] = Field(default_factory=list)
    fetched_count: int = 0
    errors: list[str] = Field(default_factory=list)
    warnings: list[str] = Field(default_factory=list)


class PrioritizedIssue(BaseModel):
    """Aggregated issue cluster ranked by priority score."""

    category: str
    severity: SeverityTier
    priority_score: float = Field(ge=0.0, le=100.0)
    total_mentions: int
    negative_mentions: int
    negative_share_pct: float
    avg_sentiment: float
    avg_rating: Optional[float] = None
    trend_delta_pct: float
    affected_sources: list[str] = Field(default_factory=list)
    top_keywords: list[str] = Field(default_factory=list)
    sample_quotes: list[str] = Field(default_factory=list)
