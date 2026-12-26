"""Realistic multi-source demo dataset generator for immediate offline exploration."""

from __future__ import annotations

import random
from datetime import datetime, timedelta, timezone

from feedback_intel.models import FeedbackItem, FeedbackSource

_POSITIVE_TEMPLATES = [
    ("Love the new dashboard!", "The updated interface is super clean, fast, and intuitive. Exporting reports takes seconds now.", 5.0),
    ("Reliable daily driver", "Been using this app for 6 months without a hitch. Sync across devices works seamlessly.", 5.0),
    ("Great customer support", "Had a question about my workspace settings and support resolved it within 10 minutes. Awesome team!", 5.0),
    ("Solid performance update", "Latest release feels noticeably snappier. Battery usage is also much better than last month.", 4.0),
    ("Very helpful analytics", "The weekly summary metrics save me hours every Monday morning. Worth every penny.", 5.0),
    ("Clean design and easy setup", "Onboarding was effortless and the dark mode looks great on OLED screens.", 4.0),
]

_NEUTRAL_TEMPLATES = [
    ("Good app, missing a few features", "Works well for basic tracking, though I wish there was a calendar view and bulk export.", 3.0),
    ("Decent overall", "Does what it promises. Navigation could be slightly more intuitive in the settings tab.", 3.0),
    ("Okay experience", "No major bugs for me, but notifications sometimes arrive a few minutes late.", 3.0),
]

_ISSUE_TEMPLATES = [
    # Crash & Stability (higher recent frequency to trigger trend spike)
    ("App crashes on startup after update", "Ever since updating to v4.2.0 the app crashes immediately on the splash screen. Completely unusable!", 1.0, True),
    ("Freezes when uploading attachments", "Every time I try to upload a PDF or screenshot the app freezes and force closes.", 1.0, True),
    ("Random crash during checkout", "App crashed twice while saving my changes and I lost all my form progress. Please fix this bug!", 1.0, True),
    # Login & Auth
    ("OTP login code never arrives", "Stuck on the login screen for 20 minutes waiting for the verification OTP email. Cannot sign in.", 1.0, True),
    ("Keeps logging me out", "Session expires every single day and biometric FaceID login fails half the time.", 2.0, False),
    # Billing & Subscriptions
    ("Charged twice after cancelling", "I cancelled my trial two days before renewal and still got billed. Need a refund immediately.", 1.0, False),
    ("Subscription pricing is confusing", "Unclear what is included in the Pro tier vs Starter plan. Unexpected paywall on basic export.", 2.0, False),
    # Performance & Battery
    ("Extremely slow loading times", "Takes 15+ seconds just to load the home feed on 5G. Huge lag when scrolling.", 2.0, False),
    ("Drains battery in background", "My phone gets hot and loses 25% battery in an hour even when the app is minimized.", 2.0, False),
    # Feature Requests
    ("Please add offline mode", "Would love to view cached items and draft notes when traveling without internet.", 3.0, False),
    ("Need Slack & Jira integration", "App is good but we really need webhook alerts to Slack when critical issues spike.", 4.0, False),
]


def generate_demo_feedback(days: int = 45, total_items: int = 180, seed: int = 42) -> list[FeedbackItem]:
    """Generate a realistic 45-day multi-source dataset with an emerging v4.2.0 crash spike."""
    rng = random.Random(seed)
    now = datetime.now(timezone.utc)
    sources = [
        (FeedbackSource.GOOGLE_PLAY.value, "com.acme.workspace", 0.45),
        (FeedbackSource.APP_STORE.value, "1098765432", 0.35),
        (FeedbackSource.SURVEY_CSV.value, "Q4_NPS_Survey.csv", 0.20),
    ]
    source_names = [s[0] for s in sources]
    source_weights = [s[2] for s in sources]
    source_ids = {s[0]: s[1] for s in sources}

    items: list[FeedbackItem] = []

    for idx in range(total_items):
        days_ago = rng.randint(0, days - 1)
        created_at = now - timedelta(
            days=days_ago,
            hours=rng.randint(0, 23),
            minutes=rng.randint(0, 59),
        )
        source = rng.choices(source_names, weights=source_weights, k=1)[0]
        is_recent = days_ago <= 10

        # Simulate a recent regression spike in the last 10 days
        roll = rng.random()
        if is_recent and roll < 0.48:
            recent_issues = [t for t in _ISSUE_TEMPLATES if t[3]]
            title, content, rating, _ = rng.choice(recent_issues)
            version = "4.2.0"
        elif roll < 0.35:
            title, content, rating, _ = rng.choice(_ISSUE_TEMPLATES)
            version = "4.1.8" if not is_recent else "4.2.0"
        elif roll < 0.50:
            title, content, rating = rng.choice(_NEUTRAL_TEMPLATES)
            version = "4.1.8"
        else:
            title, content, rating = rng.choice(_POSITIVE_TEMPLATES)
            version = "4.2.0" if is_recent else "4.1.8"

        items.append(
            FeedbackItem(
                id=f"demo-{idx + 1:04d}",
                source=source,
                app_or_survey_id=source_ids[source],
                author=f"User_{rng.randint(1000, 9999)}",
                rating=rating,
                title=title if source != FeedbackSource.GOOGLE_PLAY.value else "",
                content=content,
                created_at=created_at,
                version=version if source != FeedbackSource.SURVEY_CSV.value else None,
                language="en",
                raw_metadata={"demo": True},
            )
        )

    return items
