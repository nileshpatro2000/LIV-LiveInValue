import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.api.v1.routes.auth import auth_service_dependency
from app.core.security import AuthenticatedPrincipal
from app.dependencies import current_principal
from app.main import create_app
from app.models.user_profile import AccountStatus
from app.schemas.profile import AdminStatusUpdate


class FakeAuthService:
    def __init__(self, profile):
        self.profile = profile

    async def register(self, **kwargs):
        return self.profile, None


def test_internal_key_required_and_health_is_public(test_settings, tenant_profile) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[auth_service_dependency] = lambda: FakeAuthService(tenant_profile)

    with TestClient(app) as client:
        assert client.get("/health").status_code == 200
        denied = client.post(
            "/api/v1/auth/register",
            json={
                "email": "tenant@example.com",
                "password": "valid-password",
                "full_name": "Test Tenant",
                "requested_role": "TENANT",
            },
        )
        assert denied.status_code == 401
        assert denied.json()["error"]["code"] == "INTERNAL_SERVICE_UNAUTHORIZED"

        accepted = client.post(
            "/api/v1/auth/register",
            headers={"X-Internal-Service-Key": test_settings.internal_service_key},
            json={
                "email": "tenant@example.com",
                "password": "valid-password",
                "full_name": "Test Tenant",
                "requested_role": "TENANT",
            },
        )

    assert accepted.status_code == 200, accepted.json()
    assert accepted.json()["data"]["email_confirmation_required"] is True
    assert "access_token" not in accepted.json()["data"]
    assert "liv_refresh" not in accepted.headers.get("set-cookie", "")
    app.dependency_overrides.clear()


def test_profile_patch_rejects_trusted_fields(test_settings, tenant_profile) -> None:
    app = create_app(test_settings)
    app.dependency_overrides[current_principal] = lambda: AuthenticatedPrincipal(
        user_id=tenant_profile.id,
        role=tenant_profile.role,
        access_token="test-access",
        profile=tenant_profile,
    )

    with TestClient(app) as client:
        response = client.patch(
            "/api/v1/auth/me",
            headers={"X-Internal-Service-Key": test_settings.internal_service_key},
            json={"full_name": "Updated", "account_status": "SUSPENDED"},
        )

    assert response.status_code == 422
    assert response.json()["error"]["code"] == "VALIDATION_ERROR"
    app.dependency_overrides.clear()


def test_admin_status_reason_cannot_be_blank() -> None:
    with pytest.raises(ValidationError):
        AdminStatusUpdate(account_status=AccountStatus.SUSPENDED, reason="  ")
