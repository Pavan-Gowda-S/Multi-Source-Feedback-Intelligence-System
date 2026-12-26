"""Google Play Store review fetcher using google-play-scraper."""

from __future__ import annotations

import logging
from datetime import datetime, timezone

from google_play_scraper import Sort, reviews

from feedback_intel.fetchers.base import BaseFetcher, retry_with_backoff
from feedback_intel.models import FeedbackItem, FeedbackSource, FetchResult

logger = logging.getLogger(__name__)


class GooglePlayFetcher(BaseFetcher):
    """Fetch app reviews from Google Play Store with retry and error handling."""

    source_name = FeedbackSource.GOOGLE_PLAY.value

    def fetch(
        self,
        app_id: str,
        *,
        count: int = 100,
        lang: str = "en",
        country: str = "us",
        sort_by: str = "newest",
    ) -> FetchResult:
        """Fetch up to `count` reviews for a Google Play package ID (e.g. 'com.slack')."""
        app_id = app_id.strip()
        if not app_id:
            return FetchResult(
                source=self.source_name,
                errors=["Google Play package ID cannot be empty."],
            )

        sort_enum = Sort.NEWEST if sort_by == "newest" else Sort.MOST_RELEVANT
        all_items: list[FeedbackItem] = []
        warnings: list[str] = []
        errors: list[str] = []

        continuation_token = None
        remaining = max(1, min(count, 1000))

        try:
            while remaining > 0:
                batch_size = min(remaining, 200)

                def _call_api():
                    return reviews(
                        app_id,
                        lang=lang,
                        country=country,
                        sort=sort_enum,
                        count=batch_size,
                        continuation_token=continuation_token,
                    )

                raw_reviews, continuation_token = retry_with_backoff(
                    _call_api, retries=2, base_delay=1.0
                )

                if not raw_reviews:
                    break

                for row in raw_reviews:
                    content = str(row.get("content") or "").strip()
                    if not content:
                        continue
                    created_at = row.get("at") or datetime.now(timezone.utc)
                    score = row.get("score")
                    rating = float(score) if score is not None else None
                    review_id = str(row.get("reviewId") or hash(content))

                    all_items.append(
                        FeedbackItem(
                            id=review_id,
                            source=self.source_name,
                            app_or_survey_id=app_id,
                            author=str(row.get("userName") or "Play User"),
                            rating=rating,
                            title="",
                            content=content,
                            created_at=created_at,
                            version=row.get("reviewCreatedVersion"),
                            language=lang,
                            raw_metadata={
                                "thumbsUpCount": row.get("thumbsUpCount", 0),
                                "replyContent": row.get("replyContent"),
                            },
                        )
                    )

                remaining -= len(raw_reviews)
                if continuation_token is None:
                    break

        except Exception as exc:
            msg = f"Google Play fetch failed for '{app_id}': {exc}"
            logger.error(msg)
            errors.append(msg)

        if not all_items and not errors:
            warnings.append(
                f"No reviews returned for '{app_id}' (country={country}, lang={lang})."
            )

        return FetchResult(
            source=self.source_name,
            items=all_items,
            fetched_count=len(all_items),
            errors=errors,
            warnings=warnings,
        )
