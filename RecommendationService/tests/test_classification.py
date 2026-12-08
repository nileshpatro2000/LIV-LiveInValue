from pathlib import Path

from app.ml.complaint_classifier import classify_with_rules
from app.ml.model_registry import ModelRegistry
from app.ml.priority_rules import determine_priority
from app.ml.sentiment import analyze_sentiment
from app.models.intelligence import (
    ComplaintCategory,
    ComplaintPriority,
    SentimentLabel,
)


def test_rule_fallback_classifies_and_explains_unknown_signal(settings):
    category, confidence, signals = classify_with_rules("The wifi router loses its internet connection")

    assert category is ComplaintCategory.WIFI
    assert 0 < confidence <= 1
    assert "wifi" in signals
    registry = ModelRegistry(settings)
    prediction = registry.classify("A question about my account", "Please clarify the posted notice.")
    assert prediction.category is ComplaintCategory.OTHER
    assert prediction.model_version == "rules-fallback-v1"


def test_vader_sentiment_and_priority_rules():
    label, score = analyze_sentiment("This is an awful and frustrating experience.")
    category, confidence, _ = classify_with_rules("There is smoke near the electrical panel.")
    priority, signals = determine_priority(
        "There is smoke near the electrical panel.",
        ComplaintCategory.ELECTRICITY,
        SentimentLabel.NEGATIVE,
    )

    assert label is SentimentLabel.NEGATIVE
    assert score < 0
    assert category is ComplaintCategory.ELECTRICITY
    assert confidence > 0
    assert priority is ComplaintPriority.URGENT
    assert "smoke" in signals


def test_trained_artifact_is_loadable_and_predicts_known_category(settings):
    artifact = Path(__file__).resolve().parents[1] / "artifacts" / "classifier.joblib"
    registry = ModelRegistry(settings.model_copy(update={"model_artifact_path": artifact}))
    prediction = registry.classify(
        "WiFi keeps disconnecting",
        "The internet connection drops in my room every evening.",
    )

    assert prediction.category is ComplaintCategory.WIFI
    assert prediction.model_version == "tfidf-logistic-v1"
