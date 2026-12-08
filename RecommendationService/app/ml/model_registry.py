import logging
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import joblib

from app.core.config import Settings
from app.models.intelligence import (
    ComplaintCategory,
    ComplaintPriority,
    SentimentLabel,
)
from app.ml.complaint_classifier import classify_with_pipeline, classify_with_rules
from app.ml.priority_rules import determine_priority
from app.ml.sentiment import analyze_sentiment

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class ClassificationPrediction:
    category: ComplaintCategory
    category_confidence: float
    sentiment: SentimentLabel
    sentiment_score: float
    priority: ComplaintPriority
    model_version: str
    features_summary: dict[str, Any]


class ModelRegistry:
    def __init__(self, settings: Settings) -> None:
        self.artifact_path: Path = settings.resolved_model_artifact_path
        self.pipeline: Any | None = None
        self.categories: dict[str, ComplaintCategory] = {}
        self.model_version = "rules-fallback-v1"
        self._load()

    def _load(self) -> None:
        if not self.artifact_path.is_file():
            logger.warning("Classifier artifact is missing; rule fallback is enabled")
            return
        try:
            artifact = joblib.load(self.artifact_path)
            pipeline = artifact["pipeline"]
            model_version = artifact["model_version"]
            labels = artifact["labels"]
            categories = {label: ComplaintCategory(label) for label in labels}
            if not isinstance(model_version, str) or not model_version or not categories:
                raise ValueError("Classifier artifact metadata is invalid")
            if not callable(getattr(pipeline, "predict", None)) or not callable(
                getattr(pipeline, "predict_proba", None)
            ):
                raise ValueError("Classifier artifact pipeline is invalid")
        except (OSError, KeyError, TypeError, ValueError, ImportError) as exc:
            logger.exception("Unable to load classifier artifact")
            raise RuntimeError("The classifier artifact is invalid.") from exc
        self.pipeline = pipeline
        self.categories = categories
        self.model_version = model_version

    def classify(self, title: str, description: str) -> ClassificationPrediction:
        text = f"{title.strip()}. {description.strip()}"
        if self.pipeline is None:
            category, confidence, signals = classify_with_rules(text)
            category_engine = "rules-fallback"
        else:
            category, confidence = classify_with_pipeline(self.pipeline, text, self.categories)
            signals = []
            category_engine = "tfidf-linear"
        sentiment, sentiment_score = analyze_sentiment(text)
        priority, priority_signals = determine_priority(text, category, sentiment)
        return ClassificationPrediction(
            category=category,
            category_confidence=max(0.0, min(1.0, confidence)),
            sentiment=sentiment,
            sentiment_score=sentiment_score,
            priority=priority,
            model_version=self.model_version,
            features_summary={
                "category_engine": category_engine,
                "category_signals": signals,
                "priority_signals": priority_signals,
                "sentiment_compound": round(sentiment_score, 4),
            },
        )
