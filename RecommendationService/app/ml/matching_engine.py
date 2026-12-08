from dataclasses import dataclass
from datetime import date
from decimal import Decimal, ROUND_HALF_UP
from typing import Any

from app.models.intelligence import PropertyRoomType
from app.schemas.matching import PropertyCandidate

WEIGHT_KEYS = (
    "budget",
    "location",
    "room_type",
    "amenities",
    "availability",
    "rating",
    "freshness",
)


@dataclass(frozen=True)
class EffectivePreferences:
    city: str | None
    minimum_budget_paise: int | None
    maximum_budget_paise: int | None
    strict_budget: bool
    preferred_locations: tuple[str, ...]
    room_types: tuple[PropertyRoomType, ...]
    required_amenity_ids: frozenset[str]
    optional_amenity_ids: frozenset[str]
    available_from: date | None
    property_types: tuple[str, ...] = ()
    freshness: tuple[str, ...] = ()


@dataclass(frozen=True)
class ScoredCandidate:
    candidate: PropertyCandidate
    total_score: float
    component_scores: dict[str, float]
    explanations: list[str]


def validate_weights(weights: dict[str, Any]) -> dict[str, int]:
    if set(weights) != set(WEIGHT_KEYS):
        raise ValueError("Matching configuration has unexpected weight keys")
    if any(type(value) is not int or value < 0 for value in weights.values()):
        raise ValueError("Matching configuration weights must be nonnegative integers")
    if sum(weights.values()) != 100:
        raise ValueError("Matching configuration weights must sum to 100")
    return {key: weights[key] for key in WEIGHT_KEYS}


def score_candidates(
    candidates: list[PropertyCandidate],
    preferences: EffectivePreferences,
    weights: dict[str, int],
) -> list[ScoredCandidate]:
    normalized_weights = validate_weights(weights)
    preferred_localities = {item.casefold() for item in preferences.preferred_locations}
    selected_amenity_ids = preferences.required_amenity_ids | preferences.optional_amenity_ids
    scored: list[ScoredCandidate] = []
    for candidate in candidates:
        if preferred_localities and candidate.locality.casefold() not in preferred_localities:
            continue
        if preferences.room_types and candidate.room_type not in preferences.room_types:
            continue
        amenity_ids = {str(item.id) for item in candidate.amenities}
        if not selected_amenity_ids.issubset(amenity_ids):
            continue
        if preferences.strict_budget and not _within_budget(candidate.monthly_rent_paise, preferences):
            continue
        if preferences.property_types and candidate.property_type not in preferences.property_types:
            continue
        if preferences.freshness and candidate.freshness.overall not in preferences.freshness:
            continue
        components, explanations = _components(candidate, preferences)
        total = sum(
            normalized_weights[key] * components[key] for key in WEIGHT_KEYS
        ) / 100
        scored.append(
            ScoredCandidate(
                candidate=candidate,
                total_score=float(Decimal(str(total)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP)),
                component_scores=components,
                explanations=explanations,
            )
        )
    return sorted(
        scored,
        key=lambda item: (-item.total_score, str(item.candidate.property_id), str(item.candidate.room_id)),
    )


def _components(
    candidate: PropertyCandidate,
    preferences: EffectivePreferences,
) -> tuple[dict[str, float], list[str]]:
    scores = {
        "budget": _budget_score(candidate.monthly_rent_paise, preferences),
        "location": _location_score(candidate.locality, preferences.preferred_locations),
        "room_type": _room_score(candidate.room_type, preferences.room_types),
        "amenities": _amenity_score(
            {str(item.id) for item in candidate.amenities},
            preferences.required_amenity_ids,
            preferences.optional_amenity_ids,
        ),
        "availability": _availability_score(candidate.available_from, preferences.available_from),
        "rating": _rating_score(candidate.average_rating, candidate.review_count),
        "freshness": _freshness_score(candidate.freshness.overall),
    }
    explanations = [
        _budget_explanation(candidate.monthly_rent_paise, preferences),
        _location_explanation(candidate.locality, preferences.preferred_locations),
        _room_explanation(candidate.room_type, preferences.room_types),
        _amenity_explanation(
            {str(item.id) for item in candidate.amenities},
            preferences.required_amenity_ids,
            preferences.optional_amenity_ids,
        ),
        _availability_explanation(candidate.available_from, preferences.available_from),
        _rating_explanation(candidate.average_rating, candidate.review_count),
        _freshness_explanation(candidate.freshness.overall),
    ]
    return {key: _round(value) for key, value in scores.items()}, explanations


def _within_budget(rent: int, preferences: EffectivePreferences) -> bool:
    return (preferences.minimum_budget_paise is None or rent >= preferences.minimum_budget_paise) and (
        preferences.maximum_budget_paise is None or rent <= preferences.maximum_budget_paise
    )


def _budget_score(rent: int, preferences: EffectivePreferences) -> float:
    lower, upper = preferences.minimum_budget_paise, preferences.maximum_budget_paise
    if lower is None and upper is None:
        return 50.0
    if _within_budget(rent, preferences):
        return 100.0
    if lower is not None and rent < lower:
        return 0.0 if lower == 0 else min(100.0, rent * 100.0 / lower)
    if upper is not None and rent > upper:
        return 0.0 if rent == 0 else max(0.0, upper * 100.0 / rent)
    return 0.0


def _location_score(locality: str, preferred: tuple[str, ...]) -> float:
    if not preferred:
        return 50.0
    normalized = locality.casefold()
    for index, value in enumerate(preferred):
        if normalized == value.casefold():
            return 100.0 * (len(preferred) - index) / len(preferred)
    return 0.0


def _room_score(room_type: PropertyRoomType, preferred: tuple[PropertyRoomType, ...]) -> float:
    if not preferred:
        return 50.0
    return 100.0 if room_type in preferred else 0.0


def _amenity_score(
    available: set[str],
    required: frozenset[str],
    optional: frozenset[str],
) -> float:
    desired = required | optional
    if not desired:
        return 50.0
    return 100.0 * len(desired & available) / len(desired)


def _availability_score(available_from: date | None, desired: date | None) -> float:
    if desired is None:
        return 50.0
    if available_from is None or available_from <= desired:
        return 100.0
    days_late = (available_from - desired).days
    return max(0.0, 100.0 - 10.0 * days_late)


def _rating_score(rating: float, review_count: int) -> float:
    if review_count == 0:
        return 50.0
    return min(100.0, max(0.0, rating * 20.0))


def _freshness_score(freshness: str) -> float:
    return {"FRESH": 100.0, "NEEDS_UPDATE": 50.0, "STALE": 0.0}.get(freshness, 0.0)


def _budget_explanation(rent: int, preferences: EffectivePreferences) -> str:
    if preferences.minimum_budget_paise is None and preferences.maximum_budget_paise is None:
        return "Budget range not specified; neutral budget score."
    if _within_budget(rent, preferences):
        return f"Per-bed rent {rent} paise is within the preferred budget range."
    return f"Per-bed rent {rent} paise is outside the preferred budget range."


def _location_explanation(locality: str, preferred: tuple[str, ...]) -> str:
    if not preferred:
        return "Preferred locations not specified; neutral location score."
    for index, value in enumerate(preferred):
        if locality.casefold() == value.casefold():
            return f"{locality} matches preferred location rank {index + 1}."
    return f"{locality} is outside the preferred locations."


def _room_explanation(room_type: PropertyRoomType, preferred: tuple[PropertyRoomType, ...]) -> str:
    if not preferred:
        return "Room type not specified; neutral room-type score."
    if room_type in preferred:
        return f"{room_type.value} matches a preferred room type."
    return f"{room_type.value} is not a preferred room type."


def _amenity_explanation(available: set[str], required: frozenset[str], optional: frozenset[str]) -> str:
    desired = required | optional
    if not desired:
        return "Amenities not specified; neutral amenity score."
    matched = len(desired & available)
    return f"{matched} of {len(desired)} preferred amenities are available."


def _availability_explanation(available_from: date | None, desired: date | None) -> str:
    if desired is None:
        return "Move-in date not specified; neutral availability score."
    if available_from is None:
        return "Availability date is unspecified; listing is treated as available by the requested date."
    if available_from <= desired:
        return f"Available by the requested date ({desired.isoformat()})."
    return f"Available {available_from.isoformat()}, after the requested date."


def _rating_explanation(rating: float, review_count: int) -> str:
    if review_count == 0:
        return "No reviews yet; neutral rating score."
    return f"Average rating is {rating:.2f} from {review_count} review(s)."


def _freshness_explanation(freshness: str) -> str:
    return f"Listing freshness is {freshness.lower().replace('_', ' ')}."


def _round(value: float) -> float:
    return float(Decimal(str(value)).quantize(Decimal("0.01"), rounding=ROUND_HALF_UP))
