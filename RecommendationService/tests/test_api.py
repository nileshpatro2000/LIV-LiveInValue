from fastapi.testclient import TestClient

from app.main import create_app
from app.security.dependencies import get_session


def test_user_route_requires_service_key_and_bearer_token(settings):
    app = create_app(settings)
    with TestClient(app) as client:
        missing_key = client.get("/api/v1/preferences/me")
        assert missing_key.status_code == 401
        assert missing_key.json()["error"]["code"] == "UNAUTHENTICATED"

        missing_bearer = client.get(
            "/api/v1/preferences/me",
            headers={"X-Internal-Service-Key": settings.internal_service_key},
        )
        assert missing_bearer.status_code == 401
        assert missing_bearer.json()["error"]["code"] == "UNAUTHENTICATED"


def test_classification_supports_complaint_service_legacy_path(settings):
    app = create_app(settings)

    async def fake_session():
        yield object()

    class FakeClassificationService:
        idempotency_key = None

        async def classify(self, session, payload, idempotency_key):
            self.idempotency_key = idempotency_key
            return {
                "complaint_id": str(payload.complaint_id),
                "predicted_category": "WIFI",
                "category_confidence": 0.9,
                "predicted_sentiment": "NEGATIVE",
                "sentiment_score": -0.5,
                "predicted_priority": "MEDIUM",
                "model_version": "test-v1",
            }

    app.dependency_overrides[get_session] = fake_session
    with TestClient(app) as client:
        app.state.classification_service = FakeClassificationService()
        response = client.post(
            "/api/v1/internal/complaint-classifications",
            headers={
                "X-Internal-Service-Key": settings.internal_service_key,
                "Idempotency-Key": "complaint-classification-test",
            },
            json={
                "complaint_id": "66666666-6666-4666-8666-666666666666",
                "title": "Wifi is disconnected",
                "description": "Connection drops repeatedly.",
            },
        )

    assert response.status_code == 200
    assert response.json()["data"]["predicted_category"] == "WIFI"
    assert app.state.classification_service.idempotency_key == "complaint-classification-test"
