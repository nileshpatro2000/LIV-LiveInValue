from typing import Any
from urllib.parse import quote

import httpx

from app.core.config import Settings
from app.core.errors import SupabaseAuthError, SupabaseUnavailable


class SupabaseAuthClient:
    def __init__(self, settings: Settings, client: httpx.AsyncClient) -> None:
        self.settings = settings
        self.client = client
        self.base_url = f"{settings.supabase_url}/auth/v1"

    def _headers(
        self,
        *,
        admin: bool = False,
        access_token: str | None = None,
    ) -> dict[str, str]:
        api_key = (
            self.settings.supabase_secret_key
            if admin
            else self.settings.supabase_publishable_key
        )
        headers = {"apikey": api_key}
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        elif admin:
            headers["Authorization"] = f"Bearer {api_key}"
        return headers

    async def _request(
        self,
        method: str,
        path: str,
        *,
        admin: bool = False,
        access_token: str | None = None,
        json_body: dict[str, Any] | None = None,
    ) -> dict[str, Any]:
        try:
            response = await self.client.request(
                method,
                f"{self.base_url}/{path.lstrip('/')}",
                headers=self._headers(admin=admin, access_token=access_token),
                json=json_body,
            )
        except httpx.RequestError as exc:
            raise SupabaseUnavailable from exc

        try:
            payload = response.json() if response.content else {}
        except ValueError as exc:
            raise SupabaseUnavailable from exc

        if not response.is_success:
            if not isinstance(payload, dict):
                payload = {}
            code = str(payload.get("code") or payload.get("error_code") or payload.get("error") or "")
            message = str(
                payload.get("msg")
                or payload.get("message")
                or payload.get("error_description")
                or "Supabase Auth request failed"
            )
            raise SupabaseAuthError(response.status_code, code, message)
        if not isinstance(payload, dict):
            raise SupabaseUnavailable
        return payload

    @staticmethod
    def _user(payload: dict[str, Any]) -> dict[str, Any]:
        value = payload.get("user", payload)
        if not isinstance(value, dict) or not value.get("id"):
            raise SupabaseUnavailable
        return value

    async def sign_up(self, email: str, password: str, full_name: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "signup",
            json_body={
                "email": email,
                "password": password,
                "data": {"full_name": full_name},
            },
        )

    async def sign_in(self, email: str, password: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "token?grant_type=password",
            json_body={"email": email, "password": password},
        )

    async def refresh_session(self, refresh_token: str) -> dict[str, Any]:
        return await self._request(
            "POST",
            "token?grant_type=refresh_token",
            json_body={"refresh_token": refresh_token},
        )

    async def sign_out(self, access_token: str) -> None:
        await self._request("POST", "logout?scope=local", access_token=access_token)

    async def get_current_user(self, access_token: str) -> dict[str, Any]:
        payload = await self._request("GET", "user", access_token=access_token)
        return self._user(payload)

    async def get_user_by_id(self, user_id: str) -> dict[str, Any]:
        payload = await self._request(
            "GET",
            f"admin/users/{quote(user_id, safe='')}",
            admin=True,
        )
        return self._user(payload)

    async def set_app_metadata(self, user_id: str, updates: dict[str, Any]) -> dict[str, Any]:
        user = await self.get_user_by_id(user_id)
        metadata = user.get("app_metadata")
        if not isinstance(metadata, dict):
            metadata = {}
        payload = await self._request(
            "PUT",
            f"admin/users/{quote(user_id, safe='')}",
            admin=True,
            json_body={"app_metadata": {**metadata, **updates}},
        )
        return self._user(payload)

    async def delete_user(self, user_id: str) -> None:
        await self._request(
            "DELETE",
            f"admin/users/{quote(user_id, safe='')}",
            admin=True,
        )

    async def list_users(self, page: int, per_page: int = 100) -> list[dict[str, Any]]:
        payload = await self._request(
            "GET",
            f"admin/users?page={page}&per_page={per_page}",
            admin=True,
        )
        users = payload.get("users", [])
        if not isinstance(users, list):
            raise SupabaseUnavailable
        return [user for user in users if isinstance(user, dict)]
