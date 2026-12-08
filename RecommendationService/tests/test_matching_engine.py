import uuid
from datetime import date

import pytest

from app.ml.matching_engine import EffectivePreferences, score_candidates, validate_weights
from app.models.intelligence import PropertyRoomType
from app.schemas.matching import CandidateAmenity

BASELINE_WEIGHTS = {
    "budget": 30,
    "location": 25,
    "room_type": 15,
    "amenities": 15,
    "availability": 10,
    "rating": 3,
    "freshness": 2,
}


def preferences(**overrides) -> EffectivePreferences:
    values = {
        "city": "Hyderabad",
        "minimum_budget_paise": 700000,
        "maximum_budget_paise": 1300000,
        "strict_budget": False,
        "preferred_locations": ("Gachibowli", "Madhapur"),
        "room_types": (PropertyRoomType.SINGLE,),
        "required_amenity_ids": frozenset(),
        "optional_amenity_ids": frozenset(),
        "available_from": None,
    }
    values.update(overrides)
    return EffectivePreferences(**values)


def test_score_is_deterministic_and_matches_displayed_components(candidate_factory):
    results = score_candidates([candidate_factory()], preferences(), BASELINE_WEIGHTS)

    assert len(results) == 1
    result = results[0]
    assert result.component_scores == {
        "budget": 100.0,
        "location": 100.0,
        "room_type": 100.0,
        "amenities": 50.0,
        "availability": 50.0,
        "rating": 90.0,
        "freshness": 100.0,
    }
    expected = sum(BASELINE_WEIGHTS[key] * result.component_scores[key] for key in BASELINE_WEIGHTS) / 100
    assert result.total_score == expected
    assert result.explanations
    assert score_candidates([candidate_factory()], preferences(), BASELINE_WEIGHTS)[0] == result


def test_hard_filters_remove_unavailable_amenities_and_out_of_budget(candidate_factory):
    required = str(uuid.UUID("33333333-3333-4333-8333-333333333333"))
    has_amenity = candidate_factory(
        amenities=[CandidateAmenity(id=uuid.UUID(required), name="Laundry")]
    )
    missing_amenity = candidate_factory(
        room_id=uuid.UUID("44444444-4444-4444-8444-444444444444")
    )
    over_budget = candidate_factory(
        room_id=uuid.UUID("55555555-5555-4555-8555-555555555555"),
        monthly_rent_paise=1400000,
        amenities=[CandidateAmenity(id=uuid.UUID(required), name="Laundry")],
    )

    results = score_candidates(
        [has_amenity, missing_amenity, over_budget],
        preferences(strict_budget=True, required_amenity_ids=frozenset({required})),
        BASELINE_WEIGHTS,
    )

    assert [item.candidate.room_id for item in results] == [has_amenity.room_id]


def test_all_selected_amenities_are_hard_filters(candidate_factory):
    required_id = str(uuid.uuid4())
    optional_id = str(uuid.uuid4())
    has_all = candidate_factory(
        property_name="All selected amenities",
        amenities=[
            CandidateAmenity(id=uuid.UUID(required_id), name="Laundry"),
            CandidateAmenity(id=uuid.UUID(optional_id), name="Wi-Fi"),
        ],
    )
    missing_optional = candidate_factory(
        property_name="Missing optional amenity",
        amenities=[CandidateAmenity(id=uuid.UUID(required_id), name="Laundry")],
    )

    results = score_candidates(
        [has_all, missing_optional],
        preferences(
            required_amenity_ids=frozenset({required_id}),
            optional_amenity_ids=frozenset({optional_id}),
        ),
        BASELINE_WEIGHTS,
    )

    assert [item.candidate.property_name for item in results] == ["All selected amenities"]


def test_selected_locations_and_room_types_filter_candidates(candidate_factory):
    included = candidate_factory(
        property_name="Ameerpet Double",
        locality="Ameerpet",
        room_type="DOUBLE_SHARING",
    )
    included_other_locality = candidate_factory(
        property_name="Begumpet Double",
        locality="Begumpet",
        room_type="DOUBLE_SHARING",
    )
    wrong_locality = candidate_factory(
        property_name="Gachibowli Double",
        locality="Gachibowli",
        room_type="DOUBLE_SHARING",
    )
    wrong_room_type = candidate_factory(
        property_name="Ameerpet Single",
        locality="Ameerpet",
        room_type="SINGLE",
    )

    results = score_candidates(
        [included, included_other_locality, wrong_locality, wrong_room_type],
        preferences(
            preferred_locations=("Ameerpet", "Begumpet"),
            room_types=(PropertyRoomType.DOUBLE_SHARING,),
        ),
        BASELINE_WEIGHTS,
    )

    assert {item.candidate.property_name for item in results} == {
        "Ameerpet Double",
        "Begumpet Double",
    }


def test_soft_budget_and_availability_are_explainable(candidate_factory):
    candidate = candidate_factory(monthly_rent_paise=1500000, available_from=date(2026, 12, 10))
    result = score_candidates(
        [candidate],
        preferences(
            strict_budget=False,
            available_from=date(2026, 12, 8),
        ),
        BASELINE_WEIGHTS,
    )[0]

    assert result.component_scores["budget"] == pytest.approx(86.67)
    assert result.component_scores["availability"] == 80.0
    assert "outside the preferred budget" in result.explanations[0]


def test_configuration_rejects_missing_or_non_integer_weights():
    with pytest.raises(ValueError):
        validate_weights({"budget": 100})
    invalid = {**BASELINE_WEIGHTS, "budget": True}
    with pytest.raises(ValueError):
        validate_weights(invalid)
