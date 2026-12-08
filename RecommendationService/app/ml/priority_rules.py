import re

from app.models.intelligence import ComplaintCategory, ComplaintPriority, SentimentLabel

URGENT_PATTERNS = {
    "fire",
    "gas leak",
    "electric shock",
    "sparking",
    "smoke",
    "break-in",
    "intruder",
    "unsafe wiring",
    "water flooding",
}
HIGH_PATTERNS = {
    "urgent",
    "immediately",
    "no water",
    "power outage",
    "locked out",
    "major leak",
    "not working",
}


def determine_priority(
    text: str,
    category: ComplaintCategory,
    sentiment: SentimentLabel,
) -> tuple[ComplaintPriority, list[str]]:
    normalized = re.sub(r"\s+", " ", text.casefold())
    urgent_matches = sorted(signal for signal in URGENT_PATTERNS if signal in normalized)
    if urgent_matches or category is ComplaintCategory.SECURITY and "lock" in normalized:
        return ComplaintPriority.URGENT, urgent_matches or ["security lock concern"]
    high_matches = sorted(signal for signal in HIGH_PATTERNS if signal in normalized)
    if high_matches or (sentiment is SentimentLabel.NEGATIVE and category in {
        ComplaintCategory.ELECTRICITY,
        ComplaintCategory.WATER,
        ComplaintCategory.SECURITY,
    }):
        return ComplaintPriority.HIGH, high_matches or ["negative sentiment in a critical category"]
    if sentiment is SentimentLabel.NEGATIVE:
        return ComplaintPriority.MEDIUM, []
    return ComplaintPriority.LOW, []
