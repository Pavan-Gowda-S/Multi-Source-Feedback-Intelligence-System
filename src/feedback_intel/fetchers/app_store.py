"""Apple App Store review fetcher via official iTunes Customer Reviews RSS JSON feed."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

import requests

from feedback_intel.fetchers.base import BaseFetcher, retry_with_backoff
from feedback_intel.models import FeedbackItem, FeedbackSource, FetchResult

logger = logging.getLogger(__name__)

ITUNES_RSS_URL = (
    "https://itunes.apple.com/{country}/rss/customerreviews/"
    "id={app_id}/sortBy=mostRecent/page={page}/json"
)


class AppStoreRSSFetcher(BaseFetcher):
    """Fetch app reviews from Apple App Store public RSS JSON feed (no API key required)."""

    source_name = FeedbackSource.APP_STORE.value

    def __init__(self, timeout: float = 12.0) -> None:
        self.timeout = timeout
        self.session = requests.Session()
        self.session.headers.update(
            {"User-Agent": "FeedbackIntelligenceSystem/1.0 (+https://github.com)"}
        )

    def fetch(
        self,
        app_id: str,
        *,
        country: str = "us",
        max_pages: int = 3,
    ) -> FetchResult:
        """Fetch reviews across up to `max_pages` (1-10, ~50 reviews/page) for an Apple App ID."""
        app_id = str(app_id).strip()
        if not app_id.isdigit():
            return FetchResult(
                source=self.source_name,
                errors=[
                    f"Invalid Apple App Store ID '{app_id}'. Expected numeric ID (e.g. '389801252')."
                ],
            )

        max_pages = max(1, min(max_pages, 10))
        items: list[FeedbackItem] = []
        warnings: list[str] = []
        errors: list[str] = []

        for page in range(1, max_pages + 1):
            url = ITUNES_RSS_URL.format(country=country.lower(), app_id=app_id, page=page)
            try:
                def _get():
                    resp = self.session.get(url, timeout=self.timeout)
                    if resp.status_code == 429:
                        raise RuntimeError("Rate limited (HTTP 429) by iTunes RSS API")
                    resp.raise_for_status()
                    return resp.json()

                payload = retry_with_backoff(
                    _get,
                    retries=2,
                    base_delay=1.5,
                    exceptions=(requests.RequestException, RuntimeError, ValueError),
                )
            except Exception as exc:
                msg = f"App Store RSS page {page} failed for id={app_id}: {exc}"
                logger.warning(msg)
                if page == 1:
                    errors.append(msg)
                else:
                    warnings.append(msg)
                break

            entries = payload.get("feed", {}).get("entry", [])
            if isinstance(entries, dict):
                entries = [entries]
            if not entries:
                break

            page_count = 0
            for entry in entries:
                # Apple RSS includes app metadata as first entry (lacks 'im:rating')
                if "im:rating" not in entry:
                    continue
                content = str(entry.get("content", {}).get("label") or "").strip()
                title = str(entry.get("title", {}).get("label") or "").strip()
                if not content and not title:
                    continue

                rating_raw = entry.get("im:rating", {}).get("label")
                rating = float(rating_raw) if rating_raw is not None else None
                review_id = str(entry.get("id", {}).get("label") or hash(f"{title}:{content}"))
                author = str(entry.get("author", {}).get("name", {}).get("label") or "App Store User")
                updated_str = entry.get("updated", {}).get("label")
                created_at = updated_str if updated_str else datetime.now(timezone.utc)
                version = entry.get("im:version", {}).get("label")

                items.append(
                    FeedbackItem(
                        id=review_id,
                        source=self.source_name,
                        app_or_survey_id=app_id,
                        author=author,
                        rating=rating,
                        title=title,
                        content=content or title,
                        created_at=created_at,
                        version=version,
                        language="en",
                        raw_metadata={
                            "voteCount": entry.get("im:voteCount", {}).get("label"),
                            "voteSum": entry.get("im:voteSum", {}).get("label"),
                        },
                    )
                )
                page_count += 1

            if page_count == 0:
                break

        if not items and not errors:
            warnings.append(f"No App Store reviews found for id={app_id} (country={country}).")

        return FetchResult(
            source=self.source_name,
            items=items,
            fetched_count=len(items),
            errors=errors,
            warnings=warnings,
        )
