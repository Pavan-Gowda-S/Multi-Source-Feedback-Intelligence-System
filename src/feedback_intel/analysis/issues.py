"""Issue categorization, TF-IDF keyword extraction, and priority scoring."""

from __future__ import annotations

import re
from collections import Counter

import pandas as pd
from sklearn.feature_extraction.text import TfidfVectorizer

from feedback_intel.models import PrioritizedIssue, SeverityTier

ISSUE_TAXONOMY: dict[str, tuple[str, ...]] = {
    "Crash & Stability": (
        "crash", "crashes", "crashed", "freeze", "freezes", "frozen", "force close",
        "unusable", "bug", "bugs", "error", "stuck", "hang", "splash screen", "reboot",
    ),
    "Login & Authentication": (
        "login", "log in", "sign in", "otp", "password", "auth", "authentication",
        "verification", "biometric", "faceid", "touchid", "session", "logged out", "2fa",
    ),
    "Billing & Subscriptions": (
        "bill", "billed", "billing", "charge", "charged", "refund", "cancel", "cancelled",
        "subscription", "pricing", "price", "paywall", "trial", "payment", "invoice",
    ),
    "Performance & Battery": (
        "slow", "lag", "laggy", "loading", "battery", "drain", "drains", "heat", "hot",
        "memory", "cpu", "sluggish", "latency", "timeout", "speed",
    ),
    "UI / UX & Navigation": (
        "ui", "ux", "interface", "design", "layout", "navigation", "confusing", "dark mode",
        "button", "menu", "screen", "tab", "scroll", "font",
    ),
    "Notifications & Sync": (
        "notification", "notifications", "alert", "sync", "syncing", "delay", "late",
        "offline", "webhook", "push", "refresh",
    ),
    "Customer Support": (
        "support", "customer service", "helpdesk", "ticket", "response", "reply", "agent",
    ),
    "Feature Requests": (
        "wish", "please add", "need", "feature", "request", "integration", "export",
        "calendar", "would love", "missing", "slack", "jira",
    ),
}


def classify_issue_category(text: str, title: str = "") -> str:
    """Assign a feedback item to its best-matching product issue category."""
    combined = f"{title} {text}".lower()
    best_cat = "General Feedback"
    best_hits = 0

    for category, keywords in ISSUE_TAXONOMY.items():
        hits = 0
        for kw in keywords:
            if re.search(rf"\b{re.escape(kw)}\b", combined):
                hits += 1
        if hits > best_hits:
            best_hits = hits
            best_cat = category

    return best_cat


def extract_top_keywords(texts: list[str], top_n: int = 5) -> list[str]:
    """Extract top descriptive keywords/bigrams from a list of feedback texts."""
    cleaned = [t.strip() for t in texts if t and t.strip()]
    if not cleaned:
        return []
    if len(cleaned) < 3:
        tokens = re.findall(r"[a-zA-Z]{4,}", " ".join(cleaned).lower())
        stop = {"this", "that", "with", "from", "have", "they", "been", "very", "just", "when"}
        counts = Counter(t for t in tokens if t not in stop)
        return [word for word, _ in counts.most_common(top_n)]

    try:
        vec = TfidfVectorizer(
            stop_words="english",
            ngram_range=(1, 2),
            max_features=50,
            min_df=1,
        )
        matrix = vec.fit_transform(cleaned)
        scores = matrix.sum(axis=0).A1
        terms = vec.get_feature_names_out()
        ranked = sorted(zip(terms, scores), key=lambda x: x[1], reverse=True)
        return [str(term) for term, _ in ranked[:top_n]]
    except ValueError:
        return []


def prioritize_issues(df: pd.DataFrame) -> list[PrioritizedIssue]:
    """Compute priority scores (0-100) and severity tiers for all detected issue categories."""
    if df.empty or "issue_category" not in df.columns:
        return []

    work = df.copy()
    work["created_at"] = pd.to_datetime(work["created_at"], utc=True, errors="coerce")
    total_neg = max(1, int((work["sentiment_label"] == "Negative").sum()))

    max_date = work["created_at"].max()
    recent_cutoff = max_date - pd.Timedelta(days=10) if pd.notna(max_date) else None

    issues: list[PrioritizedIssue] = []

    for category, group in work.groupby("issue_category"):
        if category == "General Feedback":
            continue

        total_mentions = len(group)
        neg_group = group[group["sentiment_label"] == "Negative"]
        negative_mentions = len(neg_group)
        if negative_mentions == 0 and category != "Feature Requests":
            continue

        neg_share_pct = round((negative_mentions / total_neg) * 100.0, 1)
        avg_sent = float(group["sentiment_score"].mean())
        avg_rating = (
            round(float(group["rating"].dropna().mean()), 2)
            if group["rating"].notna().any()
            else None
        )

        # Trend velocity: share of mentions occurring in the most recent 10 days vs overall
        trend_delta_pct = 0.0
        if recent_cutoff is not None and group["created_at"].notna().any():
            recent_mask = group["created_at"] >= recent_cutoff
            recent_share = float(recent_mask.mean())
            overall_recent_share = float((work["created_at"] >= recent_cutoff).mean())
            if overall_recent_share > 0:
                trend_delta_pct = round(
                    ((recent_share - overall_recent_share) / overall_recent_share) * 100.0, 1
                )

        # Composite Priority Score (0-100)
        freq_pts = min(35.0, (negative_mentions / total_neg) * 70.0)
        neg_mag = max(0.0, -float(neg_group["sentiment_score"].mean())) if negative_mentions else 0.2
        severity_pts = min(30.0, neg_mag * 35.0)
        velocity_pts = min(20.0, max(0.0, trend_delta_pct / 5.0))
        rating_pts = (
            min(15.0, max(0.0, (5.0 - avg_rating) / 4.0 * 15.0))
            if avg_rating is not None
            else 7.5
        )

        priority_score = round(min(100.0, freq_pts + severity_pts + velocity_pts + rating_pts), 1)

        if priority_score >= 70:
            severity = SeverityTier.CRITICAL
        elif priority_score >= 50:
            severity = SeverityTier.HIGH
        elif priority_score >= 30:
            severity = SeverityTier.MEDIUM
        else:
            severity = SeverityTier.LOW

        quote_source = neg_group if not neg_group.empty else group
        quote_source = quote_source.sort_values("sentiment_score", ascending=True)
        quotes = [str(q) for q in quote_source["content"].head(3).tolist()]
        keywords = extract_top_keywords(quote_source["content"].tolist(), top_n=5)
        sources = sorted(group["source"].dropna().unique().tolist())

        issues.append(
            PrioritizedIssue(
                category=str(category),
                severity=severity,
                priority_score=priority_score,
                total_mentions=total_mentions,
                negative_mentions=negative_mentions,
                negative_share_pct=neg_share_pct,
                avg_sentiment=round(avg_sent, 3),
                avg_rating=avg_rating,
                trend_delta_pct=trend_delta_pct,
                affected_sources=sources,
                top_keywords=keywords,
                sample_quotes=quotes,
            )
        )

    issues.sort(key=lambda item: item.priority_score, reverse=True)
    return issues
