import base64
from typing import Any

import jwt
import pytest
import pytest_asyncio
from cryptography.hazmat.primitives.asymmetric import ec
from httpx import ASGITransport, AsyncClient, MockTransport, Request, Response

from app.core.config import Settings
from app.main import create_app

USER_ID = "7e4c236b-5775-4db4-b05b-10470c6fe83a"
TEST_ORIGIN = "http://localhost:5173"
TEST_INTERNAL_KEY = "test-internal-key-that-is-at-least-thirty-two-characters"
TEST_PRIVATE_KEY = ec.generate_private_key(ec.SECP256R1())
TEST_KID = "gateway-test-key"
CURRENT_AUTHORIZATION: dict[str, str] = {
    "user_id": USER_ID,
    "role": "TENANT",
    "account_status": "ACTIVE",
}
CALLS: list[Request] = []


def _b64url(value: int) -> str:
    byte_count = max(1, (value.bit_length() + 7) // 8)
    return base64.urlsafe_b64encode(value.to_bytes(byte_count, "big")).rstrip(b"=").decode()


PUBLIC_NUMBERS = TEST_PRIVATE_KEY.public_key().public_numbers()
TEST_JWK = {
    "kty": "EC",
    "crv": "P-256",
    "x": _b64url(PUBLIC_NUMBERS.x),
    "y": _b64url(PUBLIC_NUMBERS.y),
    "use": "sig",
    "alg": "ES256",
    "kid": TEST_KID,
}


def make_token(
    *,
    role: str = "TENANT",
    expires_in: int = 300,
    user_id: str = USER_ID,
) -> str:
    import time

    now = int(time.time())
    return jwt.encode(
        {
            "iss": "https://issuer.test/auth/v1",
            "aud": "authenticated",
            "sub": user_id,
            "iat": now,
            "exp": now + expires_in,
            "app_metadata": {"role": role},
        },
        TEST_PRIVATE_KEY,
        algorithm="ES256",
        headers={"kid": TEST_KID},
    )


def make_settings(**overrides: Any) -> Settings:
    values: dict[str, Any] = {
        "app_environment": "test",
        "debug": False,
        "allowed_origins": TEST_ORIGIN,
        "jwt_jwks_url": "https://issuer.test/auth/v1/.well-known/jwks.json",
        "jwt_issuer": "https://issuer.test/auth/v1",
        "jwt_audience": "authenticated",
        "internal_service_key": TEST_INTERNAL_KEY,
        "auth_service_url": "http://auth.test",
        "property_service_url": "http://property.test",
        "booking_service_url": "http://booking.test",
        "complaint_service_url": "http://complaint.test",
        "matching_service_url": "http://matching.test",
        "analytics_service_url": "http://analytics.test",
        "rate_limit_auth_per_window": 15,
        "rate_limit_write_per_window": 60,
    }
    values.update(overrides)
    return Settings(**values)


@pytest.fixture(autouse=True)
def reset_test_state():
    CURRENT_AUTHORIZATION.update(
        user_id=USER_ID,
        role="TENANT",
        account_status="ACTIVE",
    )
    CALLS.clear()


@pytest.fixture
def mock_transport():
    return make_mock_transport()


def make_mock_transport():
    async def handler(request: Request) -> Response:
        CALLS.append(request)
        if str(request.url) == "https://issuer.test/auth/v1/.well-known/jwks.json":
            return Response(200, json={"keys": [TEST_JWK]})
        if request.url.host == "auth.test" and request.url.path.startswith(
            "/internal/users/"
        ):
            return Response(200, json={"data": dict(CURRENT_AUTHORIZATION)})
        if request.url.host == "auth.test" and request.url.path.endswith("/auth/login"):
            return Response(
                200,
                json={"data": {"access_token": "test-access"}},
                headers={"set-cookie": "liv_refresh=refresh-value; HttpOnly; Path=/api/v1/auth; SameSite=Lax"},
            )
        if request.url.host == "auth.test" and request.url.path.endswith("/auth/refresh"):
            return Response(
                200,
                json={"data": {"access_token": "rotated-access"}},
                headers={"set-cookie": "liv_refresh=rotated-refresh; HttpOnly; Path=/api/v1/auth; SameSite=Lax"},
            )
        if request.url.host == "booking.test" and request.url.path.endswith("/payments/razorpay/webhook"):
            return Response(202, content=b'{"accepted":true}', headers={"content-type": "application/json"})
        return Response(
            200,
            json={"data": {"ok": True}, "request_id": "downstream-request-id"},
        )

    return MockTransport(handler)


@pytest_asyncio.fixture
async def gateway_client(mock_transport):
    app = create_app(make_settings(), transport=mock_transport)
    async with app.router.lifespan_context(app):
        async with AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://gateway.test",
        ) as client:
            yield client
