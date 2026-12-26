"""Unit tests for multi-source feedback fetchers and error handling."""

from __future__ import annotations

import io
from datetime import datetime, timezone
from unittest.mock import MagicMock, patch

from feedback_intel.fetchers.app_store import AppStoreRSSFetcher
from feedback_intel.fetchers.csv_loader import SurveyCSVFetcher, detect_csv_columns
from feedback_intel.fetchers.demo_data import generate_demo_feedback
from feedback_intel.fetchers.google_play import GooglePlayFetcher


def test_google_play_fetcher_success():
    fake_rows = [
        {
            "reviewId": "gp-1",
            "userName": "Alice",
            "content": "App crashes on startup!",
            "score": 1,
            "at": datetime(2026, 12, 20, 10, 0, tzinfo=timezone.utc),
            "reviewCreatedVersion": "4.2.0",
            "thumbsUpCount": 5,
        }
    ]
    with patch("feedback_intel.fetchers.google_play.reviews", return_value=(fake_rows, None)):
        res = GooglePlayFetcher().fetch("com.example.app", count=10)

    assert res.fetched_count == 1
    assert not res.errors
    assert res.items[0].source == "Google Play"
    assert res.items[0].rating == 1.0
    assert res.items[0].version == "4.2.0"


def test_google_play_fetcher_empty_id():
    res = GooglePlayFetcher().fetch("   ")
    assert res.fetched_count == 0
    assert len(res.errors) == 1


def test_app_store_rss_fetcher_success():
    fake_json = {
        "feed": {
            "entry": [
                {"im:name": {"label": "TestApp"}},  # Metadata entry without im:rating
                {
                    "id": {"label": "as-101"},
                    "title": {"label": "Smooth experience"},
                    "content": {"label": "Fast and reliable updates."},
                    "im:rating": {"label": "5"},
                    "im:version": {"label": "4.1.0"},
                    "author": {"name": {"label": "Bob"}},
                    "updated": {"label": "2026-12-21T12:00:00Z"},
                },
            ]
        }
    }
    mock_resp = MagicMock()
    mock_resp.status_code = 200
    mock_resp.json.return_value = fake_json

    fetcher = AppStoreRSSFetcher()
    with patch.object(fetcher.session, "get", return_value=mock_resp):
        res = fetcher.fetch("618783545", max_pages=1)

    assert res.fetched_count == 1
    assert not res.errors
    assert res.items[0].source == "App Store"
    assert res.items[0].rating == 5.0
    assert res.items[0].title == "Smooth experience"


def test_app_store_rss_invalid_id():
    res = AppStoreRSSFetcher().fetch("not-a-number")
    assert res.fetched_count == 0
    assert len(res.errors) == 1


def test_csv_loader_autodetect_and_nps_normalization():
    csv_text = (
        "respondent_id,submitted_at,nps_score,feedback_comment,user_email\n"
        "r1,2026-12-20,10,Love the new export feature!,a@example.com\n"
        "r2,2026-12-21,0,App crashes when saving.,b@example.com\n"
        "r3,2026-12-22,5,,c@example.com\n"
    )
    cols = detect_csv_columns(["respondent_id", "submitted_at", "nps_score", "feedback_comment", "user_email"])
    assert cols["content"] == "feedback_comment"
    assert cols["rating"] == "nps_score"

    res = SurveyCSVFetcher().fetch(io.StringIO(csv_text), survey_name="Q4_NPS")
    assert res.fetched_count == 2
    assert res.items[0].rating == 5.0
    assert res.items[1].rating == 1.0
    assert len(res.warnings) == 1


def test_demo_data_generator():
    items = generate_demo_feedback(days=30, total_items=60, seed=7)
    assert len(items) == 60
    sources = {i.source for i in items}
    assert {"Google Play", "App Store", "Survey CSV"}.issubset(sources)
