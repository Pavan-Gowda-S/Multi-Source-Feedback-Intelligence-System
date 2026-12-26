"""Time-series sentiment trend detection and anomaly flagging."""

from __future__ import annotations

from dataclasses import dataclass

import numpy as np
import pandas as pd


@dataclass(frozen=True)
class TrendSummary:
    """High-level trend direction and anomaly summary."""

    direction: str  # Improving | Declining | Stable
    sentiment_delta: float
    negative_share_delta_pp: float
    slope: float
    anomalies: list[dict[str, str | float]]


def compute_time_trends(df: pd.DataFrame, freq: str = "W") -> pd.DataFrame:
    """Aggregate feedback metrics over time buckets ('D' daily or 'W' weekly)."""
    if df.empty or "created_at" not in df.columns:
        return pd.DataFrame()

    work = df.copy()
    work["created_at"] = pd.to_datetime(work["created_at"], utc=True, errors="coerce")
    work = work.dropna(subset=["created_at"])
    if work.empty:
        return pd.DataFrame()

    work["period"] = work["created_at"].dt.tz_convert(None).dt.to_period(freq).dt.start_time

    grouped = (
        work.groupby("period", as_index=False)
        .agg(
            total_count=("id", "count"),
            avg_sentiment=("sentiment_score", "mean"),
            avg_rating=("rating", "mean"),
            positive_count=("sentiment_label", lambda s: int((s == "Positive").sum())),
            neutral_count=("sentiment_label", lambda s: int((s == "Neutral").sum())),
            negative_count=("sentiment_label", lambda s: int((s == "Negative").sum())),
        )
        .sort_values("period")
        .reset_index(drop=True)
    )

    grouped["positive_pct"] = (grouped["positive_count"] / grouped["total_count"] * 100).round(1)
    grouped["neutral_pct"] = (grouped["neutral_count"] / grouped["total_count"] * 100).round(1)
    grouped["negative_pct"] = (grouped["negative_count"] / grouped["total_count"] * 100).round(1)
    grouped["avg_sentiment"] = grouped["avg_sentiment"].round(3)
    grouped["avg_rating"] = grouped["avg_rating"].round(2)
    return grouped


def detect_trend_summary(df: pd.DataFrame, freq: str = "W") -> TrendSummary:
    """Detect overall sentiment trend direction and anomalous negative spikes."""
    trends = compute_time_trends(df, freq=freq)
    if len(trends) < 2:
        return TrendSummary(
            direction="Stable",
            sentiment_delta=0.0,
            negative_share_delta_pp=0.0,
            slope=0.0,
            anomalies=[],
        )

    mid = len(trends) // 2
    earlier = trends.iloc[:mid]
    recent = trends.iloc[mid:]

    earlier_sent = float(earlier["avg_sentiment"].mean())
    recent_sent = float(recent["avg_sentiment"].mean())
    sentiment_delta = round(recent_sent - earlier_sent, 3)

    earlier_neg_pp = float(earlier["negative_pct"].mean())
    recent_neg_pp = float(recent["negative_pct"].mean())
    neg_delta_pp = round(recent_neg_pp - earlier_neg_pp, 1)

    x = np.arange(len(trends), dtype=float)
    y = trends["avg_sentiment"].to_numpy(dtype=float)
    slope = float(np.polyfit(x, y, 1)[0]) if len(trends) >= 2 else 0.0

    if sentiment_delta >= 0.05 or slope >= 0.02:
        direction = "Improving"
    elif sentiment_delta <= -0.05 or slope <= -0.02:
        direction = "Declining"
    else:
        direction = "Stable"

    # Flag anomalous negative spikes using z-score on negative_count
    anomalies: list[dict[str, str | float]] = []
    neg_counts = trends["negative_count"].to_numpy(dtype=float)
    mean_neg = float(np.mean(neg_counts))
    std_neg = float(np.std(neg_counts))

    if std_neg > 0:
        for _, row in trends.iterrows():
            z = (float(row["negative_count"]) - mean_neg) / std_neg
            if z >= 1.4 and float(row["negative_count"]) >= 3:
                anomalies.append(
                    {
                        "period": pd.Timestamp(row["period"]).strftime("%Y-%m-%d"),
                        "negative_count": int(row["negative_count"]),
                        "negative_pct": float(row["negative_pct"]),
                        "z_score": round(z, 2),
                    }
                )

    return TrendSummary(
        direction=direction,
        sentiment_delta=sentiment_delta,
        negative_share_delta_pp=neg_delta_pp,
        slope=round(slope, 4),
        anomalies=anomalies,
    )
