"""Tests for application security configuration."""

from http import HTTPStatus

import pytest
from aiohttp.test_utils import TestClient

from photo_service_gui.app import (
    DEFAULT_SESSION_MAX_AGE_SECONDS,
    _fernet_secret_key,
    _session_cookie_secure,
    _session_max_age,
)


def test_fernet_secret_key_requires_a_valid_environment_value(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Missing and malformed keys fail fast."""
    monkeypatch.delenv("FERNET_KEY", raising=False)
    with pytest.raises(RuntimeError, match="FERNET_KEY must be set"):
        _fernet_secret_key()

    monkeypatch.setenv("FERNET_KEY", "not-a-key")
    with pytest.raises(RuntimeError, match="32-byte key"):
        _fernet_secret_key()


def test_session_configuration_is_validated(monkeypatch: pytest.MonkeyPatch) -> None:
    """Cookie flags and lifetime are parsed from explicit environment values."""
    monkeypatch.setenv("SESSION_COOKIE_SECURE", "true")
    assert _session_cookie_secure()

    monkeypatch.setenv("SESSION_COOKIE_SECURE", "false")
    assert not _session_cookie_secure()

    monkeypatch.setenv("SESSION_COOKIE_SECURE", "sometimes")
    with pytest.raises(RuntimeError, match="must be true or false"):
        _session_cookie_secure()

    monkeypatch.setenv("SESSION_MAX_AGE_SECONDS", "3600")
    assert _session_max_age() == DEFAULT_SESSION_MAX_AGE_SECONDS

    monkeypatch.setenv("SESSION_MAX_AGE_SECONDS", "0")
    with pytest.raises(RuntimeError, match="positive integer"):
        _session_max_age()


async def test_ready_endpoint(client: TestClient) -> None:
    """The application exposes the readiness probe used by service checks."""
    response = await client.get("/ready")

    assert response.status == HTTPStatus.OK
    assert await response.text() == "OK"
