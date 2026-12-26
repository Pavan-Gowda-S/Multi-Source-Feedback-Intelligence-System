"""Survey CSV loader with smart column auto-detection and custom mapping support."""

from __future__ import annotations

import hashlib
import io
from datetime import datetime, timezone
from pathlib import Path
from typing import IO, Optional

import pandas as pd

from feedback_intel.fetchers.base import BaseFetcher
from feedback_intel.models import FeedbackItem, FeedbackSource, FetchResult

TEXT_CANDIDATES = (
    "content",
    "feedback",
    "comment",
    "comments",
    "review",
    "response",
    "text",
    "message",
    "verbatim",
    "notes",
)
RATING_CANDIDATES = ("rating", "score", "stars", "nps", "csat", "satisfaction")
DATE_CANDIDATES = ("created_at", "date", "timestamp", "submitted_at", "time", "created")
AUTHOR_CANDIDATES = ("author", "user", "username", "name", "email", "respondent")
TITLE_CANDIDATES = ("title", "subject", "summary", "headline", "topic")
ID_CANDIDATES = ("id", "response_id", "review_id", "ticket_id")


def detect_csv_columns(columns: list[str]) -> dict[str, Optional[str]]:
    """Heuristically map CSV column names to canonical feedback fields."""
    lowered = {col.lower().strip(): col for col in columns}

    def _find(candidates: tuple[str, ...]) -> Optional[str]:
        for cand in candidates:
            if cand in lowered:
                return lowered[cand]
        for cand in candidates:
            for low, orig in lowered.items():
                if cand in low:
                    return orig
        return None

    return {
        "content": _find(TEXT_CANDIDATES),
        "rating": _find(RATING_CANDIDATES),
        "created_at": _find(DATE_CANDIDATES),
        "author": _find(AUTHOR_CANDIDATES),
        "title": _find(TITLE_CANDIDATES),
        "id": _find(ID_CANDIDATES),
    }


class SurveyCSVFetcher(BaseFetcher):
    """Ingest survey responses or support exports from CSV files."""

    source_name = FeedbackSource.SURVEY_CSV.value

    def fetch(
        self,
        file_or_path: str | Path | IO[bytes] | IO[str],
        *,
        survey_name: str = "Customer Survey",
        column_map: Optional[dict[str, Optional[str]]] = None,
    ) -> FetchResult:
        """Load and normalize rows from a CSV file path or file-like stream."""
        errors: list[str] = []
        warnings: list[str] = []

        try:
            if isinstance(file_or_path, (str, Path)):
                df = pd.read_csv(file_or_path)
            else:
                if hasattr(file_or_path, "seek"):
                    file_or_path.seek(0)
                raw = file_or_path.read()
                if isinstance(raw, bytes):
                    raw = raw.decode("utf-8", errors="replace")
                df = pd.read_csv(io.StringIO(raw))
        except Exception as exc:
            return FetchResult(
                source=self.source_name,
                errors=[f"Failed to parse CSV file: {exc}"],
            )

        if df.empty:
            return FetchResult(
                source=self.source_name,
                warnings=["Uploaded CSV is empty."],
            )

        detected = detect_csv_columns(list(df.columns))
        if column_map:
            for key, val in column_map.items():
                if val:
                    detected[key] = val

        content_col = detected.get("content")
        if not content_col or content_col not in df.columns:
            return FetchResult(
                source=self.source_name,
                errors=[
                    "Could not identify a feedback text column. "
                    f"Available columns: {list(df.columns)}"
                ],
            )

        rating_col = detected.get("rating")
        is_nps_scale = False
        if rating_col and rating_col in df.columns:
            numeric_ratings = pd.to_numeric(df[rating_col], errors="coerce").dropna()
            if "nps" in rating_col.lower() or (
                not numeric_ratings.empty
                and (numeric_ratings.max() > 5.0 or numeric_ratings.min() == 0.0)
            ):
                is_nps_scale = True

        items: list[FeedbackItem] = []
        skipped = 0

        for idx, row in df.iterrows():
            raw_text = row.get(content_col)
            if pd.isna(raw_text) or not str(raw_text).strip():
                skipped += 1
                continue
            content = str(raw_text).strip()

            # Rating normalization (handle 1-5 or 0-10 NPS scale)
            rating: Optional[float] = None
            if rating_col and rating_col in df.columns and not pd.isna(row.get(rating_col)):
                try:
                    val = float(row.get(rating_col))
                    if is_nps_scale and 0.0 <= val <= 10.0:
                        val = 1.0 + (val / 10.0) * 4.0
                    if 1.0 <= val <= 5.0:
                        rating = round(val, 2)
                except (TypeError, ValueError):
                    pass

            # Date parsing
            created_at: datetime = datetime.now(timezone.utc)
            date_col = detected.get("created_at")
            if date_col and date_col in df.columns and not pd.isna(row.get(date_col)):
                parsed_dt = pd.to_datetime(row.get(date_col), utc=True, errors="coerce")
                if not pd.isna(parsed_dt):
                    created_at = parsed_dt.to_pydatetime()

            author_col = detected.get("author")
            author = (
                str(row.get(author_col)).strip()
                if author_col and author_col in df.columns and not pd.isna(row.get(author_col))
                else f"Respondent #{idx + 1}"
            )

            title_col = detected.get("title")
            title = (
                str(row.get(title_col)).strip()
                if title_col and title_col in df.columns and not pd.isna(row.get(title_col))
                else ""
            )

            id_col = detected.get("id")
            if id_col and id_col in df.columns and not pd.isna(row.get(id_col)):
                item_id = str(row.get(id_col)).strip()
            else:
                digest = hashlib.sha1(f"{survey_name}:{idx}:{content}".encode("utf-8")).hexdigest()[:16]
                item_id = f"csv-{digest}"

            items.append(
                FeedbackItem(
                    id=item_id,
                    source=self.source_name,
                    app_or_survey_id=survey_name,
                    author=author,
                    rating=rating,
                    title=title,
                    content=content,
                    created_at=created_at,
                    raw_metadata={"csv_row": int(idx)},
                )
            )

        if skipped > 0:
            warnings.append(f"Skipped {skipped} rows with empty feedback text.")

        return FetchResult(
            source=self.source_name,
            items=items,
            fetched_count=len(items),
            errors=errors,
            warnings=warnings,
        )
