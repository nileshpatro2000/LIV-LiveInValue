import pytest
from httpx import ASGITransport, AsyncClient

from tests.conftest import (
    CALLS,
    CURRENT_AUTHORIZATION,
    TEST_INTERNAL_KEY,
    TEST_ORIGIN,
    USER_ID,
    make_mock_transport,
    make_settings,
    make_token,
)
from app.main import create_app


def _calls_for(host: str, suffix: str):
    return [
        call
        for call in CALLS
        if call.url.host == host and call.url.path.endswith(suffix)
    ]


@pytest.mark.asyncio
async def test_cors_preflight_is_exact_and_refresh_allows_credentials(gateway_client):
    response = await gateway_client.options(
        "/api/v1/auth/refresh",
        headers={
            "Origin": TEST_ORIGIN,
            "Access-Control-Request-Method": "POST",
            "Access-Control-Request-Headers": "content-type,x-csrf-token",
        },
    )

    assert response.status_code == 204
    assert response.headers["Access-Control-Allow-Origin"] == TEST_ORIGIN
    assert response.headers["Access-Control-Allow-Credentials"] == "true"
    assert response.headers["X-Request-ID"]
    assert CALLS == []


@pytest.mark.asyncio
async def test_cors_preflight_rejects_unlisted_origins(gateway_client):
    response = await gateway_client.options(
        "/api/v1/properties",
        headers={
            "Origin": "https://attacker.example",
            "Access-Control-Request-Method": "GET",
        },
    )

    assert response.status_code == 403
    assert "Access-Control-Allow-Origin" not in response.headers
    assert response.json()["error"]["code"] == "FORBIDDEN"


@pytest.mark.asyncio
async def test_csrf_bootstrap_issues_readable_token_and_host_only_cookie(gateway_client):
    response = await gateway_client.get(
        "/api/v1/auth/csrf",
        headers={"Origin": TEST_ORIGIN},
    )

    token = response.json()["data"]["csrf_token"]
    assert response.status_code == 200
    assert token
    assert response.headers["X-CSRF-Token"] == token
    assert "liv_csrf=" + token in response.headers["set-cookie"]
    assert "Domain=" not in response.headers["set-cookie"]
    assert response.headers["Access-Control-Allow-Credentials"] == "true"


@pytest.mark.asyncio
async def test_public_property_search_forwards_request_id_without_auth(gateway_client):
    request_id = "4e68e7de-69a7-45e8-a3a6-c633658ec1f0"
    response = await gateway_client.get(
        "/api/v1/properties?city=Pune&localities=Aundh&localities=Baner",
        headers={"Origin": TEST_ORIGIN, "X-Request-ID": request_id},
    )

    downstream = _calls_for("property.test", "/api/v1/properties")[0]
    assert response.status_code == 200
    assert downstream.url.params.get_list("localities") == ["Aundh", "Baner"]
    assert downstream.headers["X-Request-ID"] == request_id
    assert downstream.headers["X-Internal-Service-Key"] == TEST_INTERNAL_KEY
    assert "Authorization" not in downstream.headers
    assert response.headers["X-Request-ID"] == request_id
    assert response.headers["Access-Control-Allow-Origin"] == TEST_ORIGIN
    assert "Access-Control-Allow-Credentials" not in response.headers
    assert response.headers["Vary"] == "Origin"


@pytest.mark.asyncio
async def test_optional_property_auth_is_verified_and_forwarded(gateway_client):
    CURRENT_AUTHORIZATION["role"] = "OWNER"
    response = await gateway_client.get(
        f"/api/v1/properties/{USER_ID}",
        headers={"Authorization": f"Bearer {make_token(role='OWNER')}"},
    )

    downstream = _calls_for("property.test", f"/api/v1/properties/{USER_ID}")[0]
    assert response.status_code == 200
    assert _calls_for("auth.test", "/authorization-context")
    assert downstream.headers["Authorization"].startswith("Bearer ")


@pytest.mark.asyncio
async def test_protected_route_requires_bearer_token(gateway_client):
    response = await gateway_client.get("/api/v1/bookings")

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
    assert CALLS == []


@pytest.mark.asyncio
async def test_expired_jwt_is_rejected_before_authorization_lookup(gateway_client):
    response = await gateway_client.get(
        "/api/v1/bookings",
        headers={"Authorization": f"Bearer {make_token(expires_in=-300)}"},
    )

    assert response.status_code == 401
    assert response.json()["error"]["code"] == "UNAUTHENTICATED"
    assert _calls_for("auth.test", "/authorization-context") == []


@pytest.mark.asyncio
async def test_role_mismatch_is_denied(gateway_client):
    CURRENT_AUTHORIZATION["role"] = "OWNER"
    response = await gateway_client.post(
        "/api/v1/bookings",
        headers={"Authorization": f"Bearer {make_token(role='TENANT')}"},
        json={"room_id": "room", "beds_requested": 1},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "FORBIDDEN"
    assert _calls_for("booking.test", "/api/v1/bookings") == []


@pytest.mark.asyncio
async def test_inactive_account_is_denied(gateway_client):
    CURRENT_AUTHORIZATION["account_status"] = "SUSPENDED"
    response = await gateway_client.get(
        "/api/v1/bookings",
        headers={"Authorization": f"Bearer {make_token()}"},
    )

    assert response.status_code == 403
    assert response.json()["error"]["code"] == "ACCOUNT_SUSPENDED"
    assert _calls_for("booking.test", "/api/v1/bookings") == []


@pytest.mark.asyncio
async def test_role_policy_and_forwarded_verified_identity(gateway_client):
    denied = await gateway_client.post(
        "/api/v1/properties",
        headers={"Authorization": f"Bearer {make_token(role='TENANT')}"},
        json={"name": "not forwarded"},
    )
    assert denied.status_code == 403
    assert _calls_for("property.test", "/api/v1/properties") == []

    CURRENT_AUTHORIZATION["role"] = "OWNER"
    allowed = await gateway_client.post(
        "/api/v1/properties",
        headers={
            "Authorization": f"Bearer {make_token(role='OWNER')}",
            "Idempotency-Key": "create-property-001",
            "X-Request-ID": "663c47dc-ecfb-4b04-b7dd-2430cf64a427",
        },
        json={"name": "Example"},
    )
    downstream = _calls_for("property.test", "/api/v1/properties")[0]

    assert allowed.status_code == 200
    assert downstream.headers["Authorization"].startswith("Bearer ")
    assert downstream.headers["Idempotency-Key"] == "create-property-001"
    assert downstream.headers["X-Request-ID"] == "663c47dc-ecfb-4b04-b7dd-2430cf64a427"
    assert downstream.headers["X-Internal-Service-Key"] == TEST_INTERNAL_KEY


@pytest.mark.asyncio
async def test_refresh_requires_origin_and_matching_csrf_and_preserves_auth_cookie(gateway_client):
    gateway_client.cookies.set(
        "liv_refresh",
        "refresh-value",
        domain="gateway.test",
        path="/api/v1/auth",
    )
    missing_csrf = await gateway_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": TEST_ORIGIN},
    )
    assert missing_csrf.status_code == 403
    assert _calls_for("auth.test", "/api/v1/auth/refresh") == []

    gateway_client.cookies.set(
        "liv_csrf",
        "csrf-value",
        domain="gateway.test",
        path="/api/v1/auth",
    )
    gateway_client.cookies.set(
        "unrelated_cookie",
        "do-not-forward",
        domain="gateway.test",
        path="/api/v1/auth",
    )
    response = await gateway_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": TEST_ORIGIN, "X-CSRF-Token": "csrf-value"},
    )

    set_cookies = response.headers.get_list("set-cookie")
    forwarded = _calls_for("auth.test", "/api/v1/auth/refresh")[0]
    assert response.status_code == 200
    assert response.headers["Access-Control-Allow-Credentials"] == "true"
    assert any("liv_refresh=rotated-refresh" in cookie for cookie in set_cookies)
    assert any("liv_csrf=" in cookie for cookie in set_cookies)
    assert all("Domain=" not in cookie for cookie in set_cookies)
    assert forwarded.headers["Cookie"] == "liv_refresh=refresh-value"


@pytest.mark.asyncio
async def test_refresh_rejects_unlisted_origin(gateway_client):
    gateway_client.cookies.set(
        "liv_refresh",
        "refresh-value",
        domain="gateway.test",
        path="/api/v1/auth",
    )
    gateway_client.cookies.set(
        "liv_csrf",
        "csrf-value",
        domain="gateway.test",
        path="/api/v1/auth",
    )
    response = await gateway_client.post(
        "/api/v1/auth/refresh",
        headers={"Origin": "https://attacker.example", "X-CSRF-Token": "csrf-value"},
    )

    assert response.status_code == 403
    assert _calls_for("auth.test", "/api/v1/auth/refresh") == []


@pytest.mark.asyncio
async def test_logout_can_fall_back_to_refresh_cookie_when_access_token_is_expired(
    gateway_client,
):
    gateway_client.cookies.set(
        "liv_refresh",
        "refresh-value",
        domain="gateway.test",
        path="/api/v1/auth",
    )
    gateway_client.cookies.set(
        "liv_csrf",
        "csrf-value",
        domain="gateway.test",
        path="/api/v1/auth",
    )
    response = await gateway_client.post(
        "/api/v1/auth/logout",
        headers={
            "Origin": TEST_ORIGIN,
            "X-CSRF-Token": "csrf-value",
            "Authorization": f"Bearer {make_token(expires_in=-300)}",
        },
    )

    forwarded = _calls_for("auth.test", "/api/v1/auth/logout")[0]
    assert response.status_code == 200
    assert forwarded.headers["Cookie"] == "liv_refresh=refresh-value"
    assert "Authorization" not in forwarded.headers
    assert _calls_for("auth.test", "/authorization-context") == []


@pytest.mark.asyncio
async def test_webhook_is_forwarded_raw_without_user_jwt(gateway_client):
    raw_body = b'{"event":"payment.captured","payload":{"id":"evt-1"}}'
    response = await gateway_client.post(
        "/api/v1/payments/razorpay/webhook",
        content=raw_body,
        headers={
            "Content-Type": "application/json",
            "X-Razorpay-Signature": "provider-signature",
        },
    )
    forwarded = _calls_for("booking.test", "/api/v1/payments/razorpay/webhook")[0]

    assert response.status_code == 202
    assert forwarded.content == raw_body
    assert forwarded.headers["X-Razorpay-Signature"] == "provider-signature"
    assert forwarded.headers["X-Internal-Service-Key"] == TEST_INTERNAL_KEY
    assert "Authorization" not in forwarded.headers


@pytest.mark.asyncio
async def test_internal_routes_are_never_proxied(gateway_client):
    response = await gateway_client.get("/api/v1/internal/users/" + USER_ID + "/authorization-context")

    assert response.status_code == 404
    assert response.json()["error"]["code"] == "NOT_FOUND"
    assert _calls_for("auth.test", "/authorization-context") == []


@pytest.mark.asyncio
async def test_auth_rate_limit_is_applied():
    app = create_app(
        make_settings(rate_limit_auth_per_window=1),
        transport=make_mock_transport(),
    )
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://gateway.test",
        ) as client:
            first = await client.post(
                "/api/v1/auth/login",
                json={"email": "a", "password": "b"},
            )
            second = await client.post(
                "/api/v1/auth/login",
                json={"email": "a", "password": "b"},
            )

    assert first.status_code == 200
    assert second.status_code == 429
    assert second.headers["Retry-After"]
    assert second.json()["error"]["code"] == "RATE_LIMITED"


@pytest.mark.asyncio
async def test_health_and_readiness_do_not_depend_on_downstream_services(gateway_client):
    health = await gateway_client.get("/health")
    ready = await gateway_client.get("/ready")

    assert health.status_code == 200
    assert health.json() == {"status": "ok"}
    assert ready.status_code == 200
    assert ready.json() == {"status": "ready"}
    assert CALLS == []
