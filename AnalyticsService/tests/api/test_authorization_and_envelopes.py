import uuid
from datetime import date

from fastapi.testclient import TestClient

from app.api.v1.dependencies import get_session
from app.api.v1.routes.common import get_analytics_service
from app.core.config import Settings
from app.main import create_app
from app.schemas.analytics import (
    BookingMetrics,
    ComplaintMetrics,
    DateRange,
    FreshnessSummary,
    OwnerOverview,
    ReviewSummary,
)
from app.security.auth import Principal
from app.security.dependencies import current_principal

INTERNAL_KEY = "x" * 40
OWNER_ID = uuid.UUID("11111111-1111-4111-8111-111111111111")


class FakeAnalyticsService:
    async def owner_overview(self, session, owner_id, period):
        assert owner_id == OWNER_ID
        return OwnerOverview(
            period=period,
            property_count=0,
            visit_count=0,
            review_summary=ReviewSummary(average_rating=0, review_count=0),
            freshness=FreshnessSummary(
                fresh_rooms=0,
                needs_update_rooms=0,
                stale_rooms=0,
                room_count=0,
            ),
            complaints=ComplaintMetrics(
                total=0,
                open=0,
                in_progress=0,
                resolved=0,
                user_confirmed=0,
                resolution_rate=0,
                average_resolution_hours=None,
            ),
            bookings=BookingMetrics(
                requests=0,
                approved=0,
                confirmed=0,
                conversion_rate=0,
            ),
        )

    async def owner_complaints(self, session, **kwargs):
        return [], 0

    async def admin_properties(self, session, **kwargs):
        return [], 0


def client_for(role: str) -> TestClient:
    settings = Settings(
        _env_file=None,
        app_environment="test",
        database_url="postgresql+asyncpg://analytics:placeholder@localhost/liv",
        internal_service_key=INTERNAL_KEY,
        jwt_jwks_url="https://example.test/jwks",
        jwt_issuer="https://example.test/auth/v1",
    )
    app = create_app(settings)

    async def principal_override():
        return Principal(user_id=OWNER_ID, role=role)

    async def session_override():
        yield object()

    def service_override():
        return FakeAnalyticsService()

    app.dependency_overrides[current_principal] = principal_override
    app.dependency_overrides[get_session] = session_override
    app.dependency_overrides[get_analytics_service] = service_override
    return TestClient(app)


def test_owner_overview_uses_standard_envelope_and_authenticated_identity():
    with client_for("OWNER") as client:
        response = client.get(
            "/api/v1/owner/analytics/overview?from_date=2026-01-01&to_date=2026-01-31",
            headers={
                "X-Internal-Service-Key": INTERNAL_KEY,
                "Authorization": "Bearer test-token",
            },
        )

    assert response.status_code == 200
    body = response.json()
    assert body["data"]["property_count"] == 0
    assert body["data"]["visit_count"] == 0
    assert body["data"]["period"] == {
        "from_date": "2026-01-01",
        "to_date": "2026-01-31",
    }
    assert body["request_id"]


def test_owner_cannot_access_admin_analytics():
    with client_for("OWNER") as client:
        response = client.get(
            "/api/v1/admin/analytics/overview",
            headers={
                "X-Internal-Service-Key": INTERNAL_KEY,
                "Authorization": "Bearer test-token",
            },
        )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"


def test_missing_internal_service_key_is_rejected():
    with client_for("OWNER") as client:
        response = client.get("/api/v1/owner/analytics/overview")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"


def test_one_sided_date_range_uses_stable_validation_error():
    with client_for("OWNER") as client:
        response = client.get(
            "/api/v1/owner/analytics/overview?from_date=2026-01-01",
            headers={
                "X-Internal-Service-Key": INTERNAL_KEY,
                "Authorization": "Bearer test-token",
            },
        )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"


def test_date_filtered_list_returns_its_effective_period():
    with client_for("OWNER") as client:
        response = client.get(
            "/api/v1/owner/analytics/complaints",
            headers={
                "X-Internal-Service-Key": INTERNAL_KEY,
                "Authorization": "Bearer test-token",
            },
        )

    assert response.status_code == 200
    body = response.json()
    start = date.fromisoformat(body["period"]["from_date"])
    end = date.fromisoformat(body["period"]["to_date"])
    assert (end - start).days == 29
    assert body["items"] == []
    assert body["total_pages"] == 0


def test_admin_property_list_accepts_admin_and_uses_list_envelope():
    with client_for("ADMIN") as client:
        response = client.get(
            "/api/v1/admin/analytics/properties?page=2&page_size=5",
            headers={
                "X-Internal-Service-Key": INTERNAL_KEY,
                "Authorization": "Bearer test-token",
            },
        )

    assert response.status_code == 200
    assert response.json()["page"] == 2
    assert response.json()["page_size"] == 5
    assert response.json()["items"] == []
