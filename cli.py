"""Headless CLI for ingesting multi-source feedback, running analysis, and exporting PDF."""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

_SRC_DIR = Path(__file__).resolve().parent / "src"
if str(_SRC_DIR) not in sys.path:
    sys.path.insert(0, str(_SRC_DIR))

from feedback_intel.analysis.issues import prioritize_issues
from feedback_intel.analysis.pipeline import enrich_items
from feedback_intel.analysis.trends import detect_trend_summary
from feedback_intel.fetchers.app_store import AppStoreRSSFetcher
from feedback_intel.fetchers.csv_loader import SurveyCSVFetcher
from feedback_intel.fetchers.demo_data import generate_demo_feedback
from feedback_intel.fetchers.google_play import GooglePlayFetcher
from feedback_intel.reporting.pdf_generator import generate_weekly_pdf
from feedback_intel.storage import FeedbackStore


def main() -> int:
    parser = argparse.ArgumentParser(description="Multi-Source Feedback Intelligence CLI")
    parser.add_argument("--play-id", help="Google Play package ID (e.g. com.slack)")
    parser.add_argument("--play-count", type=int, default=100, help="Google Play reviews to fetch")
    parser.add_argument("--appstore-id", help="Apple App Store numeric ID (e.g. 618783545)")
    parser.add_argument("--appstore-pages", type=int, default=2, help="App Store RSS pages")
    parser.add_argument("--csv", help="Path to survey CSV file")
    parser.add_argument("--demo", action="store_true", help="Load synthetic multi-source demo data")
    parser.add_argument("--db", default="data/feedback.db", help="SQLite database path")
    parser.add_argument("--pdf", default="reports/weekly_report.pdf", help="Output PDF report path")
    parser.add_argument("--product-name", default="Product Feedback Intelligence")
    args = parser.parse_args()

    store = FeedbackStore(args.db)
    collected = []

    if args.demo:
        collected.extend(generate_demo_feedback())
    if args.play_id:
        res = GooglePlayFetcher().fetch(args.play_id, count=args.play_count)
        print(f"Google Play: fetched {res.fetched_count}, errors={res.errors}")
        collected.extend(res.items)
    if args.appstore_id:
        res = AppStoreRSSFetcher().fetch(args.appstore_id, max_pages=args.appstore_pages)
        print(f"App Store RSS: fetched {res.fetched_count}, errors={res.errors}")
        collected.extend(res.items)
    if args.csv:
        res = SurveyCSVFetcher().fetch(args.csv)
        print(f"Survey CSV: fetched {res.fetched_count}, errors={res.errors}")
        collected.extend(res.items)

    if collected:
        enriched = enrich_items(collected)
        saved = store.upsert_items(enriched)
        print(f"Saved/updated {saved} records in {args.db}.")

    df = store.load_dataframe()
    if df.empty:
        print("No feedback in database. Pass --demo, --play-id, --appstore-id, or --csv.")
        return 1

    trend = detect_trend_summary(df)
    issues = prioritize_issues(df)
    print(f"Total records: {len(df)} | Trend: {trend.direction} ({trend.sentiment_delta:+.3f})")
    for iss in issues[:5]:
        print(
            f"  [{iss.severity.value}] {iss.category}: "
            f"score={iss.priority_score}, neg={iss.negative_mentions}"
        )

    generate_weekly_pdf(df, output_path=args.pdf, product_name=args.product_name)
    print(f"PDF report written to {args.pdf}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
