import pytest
from pydantic import ValidationError

from tests.conftest import TEST_ORIGIN, make_settings


def test_origin_allowlist_rejects_wildcards_and_paths():
    with pytest.raises(ValidationError):
        make_settings(allowed_origins="*")
    with pytest.raises(ValidationError):
        make_settings(allowed_origins="https://app.example/path")


def test_deployed_origins_and_cookie_require_https_and_secure():
    with pytest.raises(ValidationError):
        make_settings(
            app_environment="production",
            allowed_origins=TEST_ORIGIN,
            refresh_cookie_secure=True,
        )
    with pytest.raises(ValidationError):
        make_settings(
            app_environment="production",
            allowed_origins="https://app.example",
            refresh_cookie_secure=False,
        )

    deployed = make_settings(
        app_environment="production",
        allowed_origins="https://app.example",
        refresh_cookie_secure=True,
        refresh_cookie_samesite="None",
    )
    assert deployed.allowed_origins_list == {"https://app.example"}
