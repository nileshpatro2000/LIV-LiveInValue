from datetime import date

from app.ml.matching_engine import EffectivePreferences
from app.models.intelligence import PropertyRoomType
from app.services.recommendation_service import RecommendationService


def test_property_search_filters_include_selected_areas_room_types_amenities_and_move_in_date():
    preferences = EffectivePreferences(
        city="Hyderabad",
        minimum_budget_paise=500_000,
        maximum_budget_paise=2_000_000,
        strict_budget=False,
        preferred_locations=("Ameerpet",),
        room_types=(PropertyRoomType.DOUBLE_SHARING,),
        required_amenity_ids=frozenset({"required-amenity"}),
        optional_amenity_ids=frozenset({"optional-amenity"}),
        available_from=date(2027, 1, 1),
    )

    assert RecommendationService._property_search_filters(preferences) == {
        "city": "Hyderabad",
        "localities": ["Ameerpet"],
        "room_types": [PropertyRoomType.DOUBLE_SHARING],
        "amenity_ids": ["optional-amenity", "required-amenity"],
        "available_from": date(2027, 1, 1),
    }
