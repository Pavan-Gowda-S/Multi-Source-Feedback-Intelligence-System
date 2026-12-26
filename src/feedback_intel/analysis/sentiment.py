"""Sentiment analysis engine with calibrated confidence scoring."""

from __future__ import annotations

from dataclasses import dataclass

from textblob import TextBlob
from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from feedback_intel.models import SentimentLabel


@dataclass(frozen=True)
class SentimentPrediction:
    """Result of sentiment classification for a single feedback text."""

    label: str
    score: float
    confidence: float


class SentimentAnalyzer:
    """Ensemble sentiment analyzer combining VADER and TextBlob with confidence calibration."""

    def __init__(self, pos_threshold: float = 0.08, neg_threshold: float = -0.08) -> None:
        self._vader = SentimentIntensityAnalyzer()
        self.pos_threshold = pos_threshold
        self.neg_threshold = neg_threshold

    def predict(self, text: str, title: str = "") -> SentimentPrediction:
        """Classify text sentiment and compute a calibrated confidence score in [0, 1]."""
        combined = f"{title}. {text}".strip(" .")
        if not combined:
            return SentimentPrediction(
                label=SentimentLabel.NEUTRAL.value,
                score=0.0,
                confidence=0.5,
            )

        vader_compound = float(self._vader.polarity_scores(combined)["compound"])
        blob_polarity = float(TextBlob(combined).sentiment.polarity)

        # Weighted ensemble favoring VADER for short/informal app reviews
        score = max(-1.0, min(1.0, 0.70 * vader_compound + 0.30 * blob_polarity))

        if score >= self.pos_threshold:
            label = SentimentLabel.POSITIVE.value
        elif score <= self.neg_threshold:
            label = SentimentLabel.NEGATIVE.value
        else:
            label = SentimentLabel.NEUTRAL.value

        # Confidence combines polarity magnitude, cross-model agreement, and length factor
        magnitude = abs(score)
        agreement = 1.0 - min(1.0, abs(vader_compound - blob_polarity) / 2.0)
        word_count = len(combined.split())
        length_factor = min(1.0, word_count / 8.0)

        if label == SentimentLabel.NEUTRAL.value:
            raw_conf = 0.50 + 0.30 * (1.0 - magnitude) + 0.15 * agreement
        else:
            raw_conf = 0.45 + 0.35 * magnitude + 0.15 * agreement + 0.05 * length_factor

        confidence = round(max(0.35, min(0.99, raw_conf)), 4)
        return SentimentPrediction(
            label=label,
            score=round(score, 4),
            confidence=confidence,
        )
