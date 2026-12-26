"""Unit & integration tests for sentiment analysis, trends, issue prioritization, storage, and PDF."""

from __future__ import annotations

from pathlib import Path

from feedback_intel.analysis.issues import classify_issue_category, prioritize_issues
from feedback_intel.analysis.pipeline import enrich_items
from feedback_intel.analysis.sentiment import SentimentAnalyzer
from feedback_intel.analysis.trends import compute_time_trends, detect_trend_summary
from feedback_intel.fetchers.demo_data import generate_demo_feedback
from feedback_intel.reporting.pdf_generator import generate_weekly_pdf
from feedback_intel.storage import FeedbackStore


def test_sentiment_analyzer_confidence_and_labels():
    analyzer = SentimentAnalyzer()
    pos = analyzer.predict("Absolutely love this app! Fast, clean, and super reliable.")
    neg = analyzer.predict("Terrible update. App crashes constantly and freezes on login.")
    neu = analyzer.predict("The app opens.")

    assert pos.label == "Positive"
    assert pos.score > 0.2
    assert 0.5 <= pos.confidence <= 0.99

    assert neg.label == "Negative"
    assert neg.score < -0.2
    assert 0.5 <= neg.confidence <= 0.99

    assert neu.label == "Neutral"
    assert 0.35 <= neu.confidence <= 0.99


def test_issue_classification_and_prioritization():
    assert classify_issue_category("App crashes on startup after update") == "Crash & Stability"
    assert classify_issue_category("OTP verification code never arrives") == "Login & Authentication"
    assert classify_issue_category("Charged twice after cancelling trial") == "Billing & Subscriptions"

    items = enrich_items(generate_demo_feedback(days=40, total_items=150, seed=42))
    store = FeedbackStore(Path("data/test_temp.db"))
    store.clear()
    store.upsert_items(items)
    df = store.load_dataframe()

    issues = prioritize_issues(df)
    assert len(issues) >= 3
    assert issues[0].priority_score >= issues[1].priority_score
    assert issues[0].negative_mentions > 0
    store.clear()


def test_sqlite_deduplication(tmp_path: Path):
    db_file = tmp_path / "feedback.db"
    store = FeedbackStore(db_file)
    items = enrich_items(generate_demo_feedback(days=10, total_items=25, seed=1))
    store.upsert_items(items)
    store.upsert_items(items)  # duplicate upsert
    assert store.count() == 25


def test_trends_and_pdf_generation(tmp_path: Path):
    items = enrich_items(generate_demo_feedback(days=42, total_items=140, seed=99))
    store = FeedbackStore(tmp_path / "feedback.db")
    store.upsert_items(items)
    df = store.load_dataframe()

    trends = compute_time_trends(df, freq="W")
    assert not trends.empty
    summary = detect_trend_summary(df, freq="W")
    assert summary.direction in {"Improving", "Declining", "Stable"}

    pdf_out = tmp_path / "weekly_report.pdf"
    pdf_bytes = generate_weekly_pdf(df, output_path=pdf_out, product_name="TestApp")
    assert pdf_bytes.startswith(b"%PDF-")
    assert pdf_out.exists()
    assert pdf_out.stat().st_size > 5000
