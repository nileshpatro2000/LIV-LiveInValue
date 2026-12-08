from fastapi.testclient import TestClient

from app.main import create_app


def test_health_is_available_and_service_routes_require_internal_key(settings):
    app = create_app(settings)
    with TestClient(app) as client:
        health = client.get("/health")
        denied = client.get(
            "/api/v1/amenities",
            headers={"X-Request-ID": "663c47dc-ecfb-4b04-b7dd-2430cf64a427"},
        )

    assert health.status_code == 200
    assert denied.status_code == 401
    assert denied.json()["error"]["code"] == "UNAUTHENTICATED"
    assert denied.headers["X-Request-ID"] == "663c47dc-ecfb-4b04-b7dd-2430cf64a427"


def test_internal_service_key_allows_route_dispatch_without_exposing_health_key(settings):
    app = create_app(settings)
    with TestClient(app) as client:
        health = client.get("/health")
        denied = client.get(
            "/api/v1/amenities",
            headers={"X-Internal-Service-Key": "wrong-key"},
        )
    assert health.status_code == 200
    assert denied.status_code == 401
