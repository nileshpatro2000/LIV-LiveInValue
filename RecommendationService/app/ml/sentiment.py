from functools import lru_cache

from vaderSentiment.vaderSentiment import SentimentIntensityAnalyzer

from app.models.intelligence import SentimentLabel


@lru_cache(maxsize=1)
def _analyzer() -> SentimentIntensityAnalyzer:
    return SentimentIntensityAnalyzer()


def analyze_sentiment(text: str) -> tuple[SentimentLabel, float]:
    score = float(_analyzer().polarity_scores(text)["compound"])
    if score >= 0.05:
        label = SentimentLabel.POSITIVE
    elif score <= -0.05:
        label = SentimentLabel.NEGATIVE
    else:
        label = SentimentLabel.NEUTRAL
    return label, score
