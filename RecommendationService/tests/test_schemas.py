import uuid

import pytest
from pydantic import ValidationError

from app.schemas.preferences import PreferenceWrite


def test_preference_schema_rejects_weights_and_invalid_ranges():
    with pytest.raises(ValidationError):
        PreferenceWrite(city="Hyderabad", weights={"budget": 100})
    with pytest.raises(ValidationError):
        PreferenceWrite(
            city="Hyderabad",
            minimum_budget_paise=900000,
            maximum_budget_paise=800000,
        )


def test_preference_schema_rejects_ambiguous_amenity_selection():
    amenity_id = uuid.uuid4()
    with pytest.raises(ValidationError):
        PreferenceWrite(
            city="Hyderabad",
            required_amenity_ids=[amenity_id],
            optional_amenity_ids=[amenity_id],
        )
