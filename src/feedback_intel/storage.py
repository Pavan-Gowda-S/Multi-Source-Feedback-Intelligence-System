"""SQLite persistence layer with deduplication and DataFrame export."""

from __future__ import annotations

import json
import sqlite3
from pathlib import Path
from typing import Iterable

import pandas as pd

from feedback_intel.models import FeedbackItem


DEFAULT_DB_PATH = Path("data/feedback.db")


class FeedbackStore:
    """Persistent SQLite store for normalized and enriched feedback items."""

    def __init__(self, db_path: str | Path = DEFAULT_DB_PATH) -> None:
        self.db_path = Path(db_path)
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self._init_schema()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.execute(
                """
                CREATE TABLE IF NOT EXISTS feedback (
                    id TEXT NOT NULL,
                    source TEXT NOT NULL,
                    app_or_survey_id TEXT NOT NULL,
                    author TEXT NOT NULL,
                    rating REAL,
                    title TEXT NOT NULL,
                    content TEXT NOT NULL,
                    created_at TEXT NOT NULL,
                    version TEXT,
                    language TEXT NOT NULL,
                    raw_metadata TEXT NOT NULL,
                    sentiment_label TEXT,
                    sentiment_score REAL,
                    confidence REAL,
                    issue_category TEXT,
                    PRIMARY KEY (source, id)
                )
                """
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_feedback_created_at ON feedback(created_at)"
            )
            conn.execute(
                "CREATE INDEX IF NOT EXISTS idx_feedback_source ON feedback(source)"
            )
            conn.commit()

    def upsert_items(self, items: Iterable[FeedbackItem]) -> int:
        """Insert or update feedback items, deduplicating on (source, id)."""
        rows = [
            (
                item.id,
                item.source,
                item.app_or_survey_id,
                item.author,
                item.rating,
                item.title,
                item.content,
                item.created_at.isoformat(),
                item.version,
                item.language,
                json.dumps(item.raw_metadata, default=str),
                item.sentiment_label,
                item.sentiment_score,
                item.confidence,
                item.issue_category,
            )
            for item in items
        ]
        if not rows:
            return 0

        with self._connect() as conn:
            conn.executemany(
                """
                INSERT INTO feedback (
                    id, source, app_or_survey_id, author, rating, title, content,
                    created_at, version, language, raw_metadata,
                    sentiment_label, sentiment_score, confidence, issue_category
                ) VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?, ?)
                ON CONFLICT(source, id) DO UPDATE SET
                    rating = excluded.rating,
                    title = excluded.title,
                    content = excluded.content,
                    version = excluded.version,
                    sentiment_label = COALESCE(excluded.sentiment_label, feedback.sentiment_label),
                    sentiment_score = COALESCE(excluded.sentiment_score, feedback.sentiment_score),
                    confidence = COALESCE(excluded.confidence, feedback.confidence),
                    issue_category = COALESCE(excluded.issue_category, feedback.issue_category)
                """,
                rows,
            )
            conn.commit()
        return len(rows)

    def load_dataframe(self) -> pd.DataFrame:
        """Load all feedback records into a typed pandas DataFrame."""
        with self._connect() as conn:
            df = pd.read_sql_query(
                "SELECT * FROM feedback ORDER BY created_at DESC", conn
            )
        if df.empty:
            return df
        df["created_at"] = pd.to_datetime(df["created_at"], utc=True, errors="coerce")
        df["rating"] = pd.to_numeric(df["rating"], errors="coerce")
        df["sentiment_score"] = pd.to_numeric(df["sentiment_score"], errors="coerce")
        df["confidence"] = pd.to_numeric(df["confidence"], errors="coerce")
        return df

    def count(self) -> int:
        """Return total number of stored feedback items."""
        with self._connect() as conn:
            row = conn.execute("SELECT COUNT(*) AS cnt FROM feedback").fetchone()
        return int(row["cnt"]) if row else 0

    def clear(self) -> None:
        """Remove all feedback records from the store."""
        with self._connect() as conn:
            conn.execute("DELETE FROM feedback")
            conn.commit()
