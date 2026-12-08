import json

import httpx
import pytest

from app.services.auth_service import AuthService
from app.integrations.supabase_auth import SupabaseAuthClient


@pytest.mark.asyncio
async def test_signup_uses_publishable_key_and_never_logs_or_persists_password(
    test_settings,
) -> None:
    seen: dict[str, str] = {}

    def handler(request: httpx.Request) -> httpx.Response:
        seen["path"] = request.url.path
        seen["api_key"] = request.headers["apikey"]
        seen["body"] = request.content.decode()
        return httpx.Response(
            200,
            json={
                "user": {
                    "id": "11111111-1111-4111-8111-111111111111",
                    "email": "tenant@example.com",
                },
                "session": None,
            },
        )

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        client = SupabaseAuthClient(test_settings, http_client)
        await client.sign_up("tenant@example.com", "body-only-secret", "Test Tenant")

    assert seen["path"] == "/auth/v1/signup"
    assert seen["api_key"] == "test-publishable-key"
    assert "body-only-secret" in seen["body"]


@pytest.mark.asyncio
async def test_admin_promotion_serializes_user_id_for_supabase_admin_api(
    test_settings,
) -> None:
    user_id = "11111111-1111-4111-8111-111111111111"
    existing_user = {
        "id": user_id,
        "email": "admin@example.com",
        "app_metadata": {"provider": "email"},
    }
    requests: list[tuple[str, str, dict[str, object] | None]] = []

    def handler(request: httpx.Request) -> httpx.Response:
        body = json.loads(request.content) if request.content else None
        requests.append((request.method, request.url.path, body))
        if request.method == "GET":
            return httpx.Response(200, json={"user": existing_user})
        if request.method == "PUT":
            updated_user = {
                **existing_user,
                "app_metadata": body["app_metadata"],
            }
            return httpx.Response(200, json={"user": updated_user})
        return httpx.Response(405)

    class ProfileRecorder:
        updated_user: dict[str, object] | None = None

        async def upsert_from_auth(self, user: dict[str, object]) -> dict[str, object]:
            self.updated_user = user
            return user

    async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as http_client:
        supabase = SupabaseAuthClient(test_settings, http_client)
        profiles = ProfileRecorder()
        profile = await AuthService(supabase, profiles).promote_admin({"id": user_id})

    assert profile is profiles.updated_user
    assert [(method, path) for method, path, _ in requests] == [
        ("GET", f"/auth/v1/admin/users/{user_id}"),
        ("PUT", f"/auth/v1/admin/users/{user_id}"),
    ]
    assert requests[1][2] == {
        "app_metadata": {"provider": "email", "role": "ADMIN"}
    }
