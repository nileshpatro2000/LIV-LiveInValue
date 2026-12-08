import asyncio
import json
import time
import uuid

import httpx
import jwt
import pytest
from cryptography.hazmat.primitives.asymmetric import ec

from app.core.errors import AppError
from app.security.auth import JwtVerifier


def test_supabase_jwt_is_verified_and_role_comes_from_app_metadata(settings):
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(private_key.public_key()))
    public_jwk.update({"kid": "property-test", "use": "sig", "alg": "ES256"})
    user_id = uuid.uuid4()
    token = jwt.encode(
        {
            "sub": str(user_id),
            "iss": settings.jwt_issuer,
            "aud": settings.supabase_jwt_audience,
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
            "app_metadata": {"role": "OWNER"},
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "property-test"},
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"keys": [public_jwk]})

    async def verify():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await JwtVerifier(settings, client).verify(token)

    principal = asyncio.run(verify())
    assert principal.user_id == user_id
    assert principal.role == "OWNER"


def test_jwt_with_untrusted_role_is_rejected(settings):
    private_key = ec.generate_private_key(ec.SECP256R1())
    public_jwk = json.loads(jwt.algorithms.ECAlgorithm.to_jwk(private_key.public_key()))
    public_jwk.update({"kid": "property-test", "use": "sig", "alg": "ES256"})
    token = jwt.encode(
        {
            "sub": str(uuid.uuid4()),
            "iss": settings.jwt_issuer,
            "aud": settings.supabase_jwt_audience,
            "iat": int(time.time()),
            "exp": int(time.time()) + 300,
            "app_metadata": {"role": "SUPERUSER"},
        },
        private_key,
        algorithm="ES256",
        headers={"kid": "property-test"},
    )

    def handler(request: httpx.Request) -> httpx.Response:
        return httpx.Response(200, json={"keys": [public_jwk]})

    async def verify():
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler)) as client:
            return await JwtVerifier(settings, client).verify(token)

    with pytest.raises(AppError) as raised:
        asyncio.run(verify())
    assert raised.value.code == "UNAUTHENTICATED"
