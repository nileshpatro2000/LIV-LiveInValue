import re
from typing import Any

from app.models.intelligence import ComplaintCategory

CATEGORY_SIGNALS: dict[ComplaintCategory, tuple[str, ...]] = {
    ComplaintCategory.WIFI: ("wifi", "wi-fi", "internet", "router", "broadband", "network"),
    ComplaintCategory.WATER: ("water", "tap", "plumbing", "leak", "shower", "drain"),
    ComplaintCategory.ELECTRICITY: ("electric", "power", "outlet", "socket", "breaker", "voltage"),
    ComplaintCategory.CLEANLINESS: ("clean", "dirty", "garbage", "pest", "mold", "hygiene"),
    ComplaintCategory.FOOD: ("food", "meal", "kitchen", "breakfast", "dinner", "catering"),
    ComplaintCategory.MAINTENANCE: ("repair", "broken", "maintenance", "furniture", "door", "window"),
    ComplaintCategory.SECURITY: ("security", "lock", "key", "guard", "intruder", "camera"),
    ComplaintCategory.NOISE: ("noise", "noisy", "loud", "music", "disturbance", "quiet"),
}


def classify_with_rules(text: str) -> tuple[ComplaintCategory, float, list[str]]:
    normalized = re.sub(r"[^a-z0-9\s-]", " ", text.casefold())
    tokens = set(normalized.split())
    matches: list[tuple[int, ComplaintCategory, list[str]]] = []
    for category, signals in CATEGORY_SIGNALS.items():
        found = [signal for signal in signals if signal in normalized or signal in tokens]
        if found:
            matches.append((len(found), category, found))
    if not matches:
        return ComplaintCategory.OTHER, 0.3, []
    matches.sort(key=lambda item: (-item[0], item[1].value))
    count, category, found = matches[0]
    confidence = min(0.85, 0.45 + 0.1 * (count - 1))
    return category, confidence, found


def classify_with_pipeline(
    pipeline: Any,
    text: str,
    categories: dict[str, ComplaintCategory],
) -> tuple[ComplaintCategory, float]:
    prediction = str(pipeline.predict([text])[0])
    if prediction not in categories:
        raise ValueError("Classifier returned an unknown category")
    probabilities = pipeline.predict_proba([text])[0]
    confidence = float(max(probabilities))
    return categories[prediction], confidence
