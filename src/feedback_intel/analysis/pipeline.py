"""End-to-end analysis pipeline enriching feedback items and DataFrames."""

from __future__ import annotations

from typing import Iterable

import pandas as pd

from feedback_intel.analysis.issues import classify_issue_category
from feedback_intel.analysis.sentiment import SentimentAnalyzer
from feedback_intel.models import FeedbackItem


def enrich_items(
    items: Iterable[FeedbackItem],
    analyzer: SentimentAnalyzer | None = None,
) -> list[FeedbackItem]:
    """Run sentiment and issue classification on FeedbackItem objects."""
    engine = analyzer or SentimentAnalyzer()
    enriched: list[FeedbackItem] = []

    for item in items:
        pred = engine.predict(item.content, title=item.title)
        category = classify_issue_category(item.content, title=item.title)
        enriched.append(
            item.model_copy(
                update={
                    "sentiment_label": pred.label,
                    "sentiment_score": pred.score,
                    "confidence": pred.confidence,
                    "issue_category": category,
                }
            )
        )
    return enriched


def enrich_dataframe(
    df: pd.DataFrame,
    analyzer: SentimentAnalyzer | None = None,
) -> pd.DataFrame:
    """Enrich a feedback DataFrame in-place (returning a copy) if analysis columns are missing."""
    if df.empty:
        return df

    engine = analyzer or SentimentAnalyzer()
    out = df.copy()

    labels: list[str] = []
    scores: list[float] = []
    confs: list[float] = []
    categories: list[str] = []

    for _, row in out.iterrows():
        content = str(row.get("content") or "")
        title = str(row.get("title") or "")
        pred = engine.predict(content, title=title)
        labels.append(pred.label)
        scores.append(pred.score)
        confs.append(pred.confidence)
        categories.append(classify_issue_category(content, title=title))

    out["sentiment_label"] = labels
    out["sentiment_score"] = scores
    out["confidence"] = confs
    out["issue_category"] = categories
    return out
