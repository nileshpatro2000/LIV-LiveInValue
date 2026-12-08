import uuid

import pytest

from app.core.config import Settings
from app.schemas.matching import CandidateFreshness, PropertyCandidate


@pytest.fixture
def settings(tmp_path) -> Settings:
    return Settings(
        app_environment="test",
        database_url="postgresql+asyncpg://user:password@localhost/liv",
        internal_service_key="t" * 40,
        property_service_url="http://localhost:8002",
        jwt_jwks_url="https://example.test/jwks",
        jwt_issuer="https://example.test/auth/v1",
        jwt_audience="authenticated",
        model_artifact_path=tmp_path / "missing.joblib",
    )


@pytest.fixture
def candidate_factory():
    def make_candidate(**overrides) -> PropertyCandidate:
        values = {
            "property_id": uuid.UUID("11111111-1111-4111-8111-111111111111"),
            "property_name": "LIV Sample",
            "room_id": uuid.UUID("22222222-2222-4222-8222-222222222222"),
            "room_number": "101",
            "room_type": "SINGLE",
            "monthly_rent_paise": 900000,
            "available_beds": 2,
            "available_from": None,
            "amenities": [],
            "property_type": "PG",
            "locality": "Gachibowli",
            "city": "Hyderabad",
            "average_rating": 4.5,
            "review_count": 4,
            "freshness": CandidateFreshness(overall="FRESH"),
        }
        values.update(overrides)
        return PropertyCandidate.model_validate(values)

    return make_candidate
