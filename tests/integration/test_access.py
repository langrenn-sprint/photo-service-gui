"""Integration tests for access control.

Only admin and result-admin may use the pages behind login: they use Google
Cloud Storage with the service's own credentials, so the GUI's own check is
the only access control there. The session cookie is encrypted with
FERNET_KEY; a cookie made with any other key is not accepted.
"""

import ast
import base64
import json
import time
from http import HTTPStatus
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

import pytest
from aiohttp_session import Session
from cryptography.fernet import Fernet

from photo_service_gui.adapters import UserAdapter
from photo_service_gui.adapters.user_adapter import store_token
from photo_service_gui.app import _fernet_secret_key
from photo_service_gui.views import utils
from photo_service_gui.views.utils import (
    LOGIN_REQUIRED,
    NO_ACCESS,
    check_login_open,
)

COOKIE = "AIOHTTP_SESSION"
PROTECTED_PAGES = [
    "/config?event_id=e1",
    "/photos?event_id=e1",
    "/status?event_id=e1",
    "/video_events?event_id=e1",
]
# Written out here, not imported, so the tests fail if the code changes them:
PHOTO_ROLES = ["admin", "result-admin"]
ROLES_WITHOUT_PHOTO_RIGHTS = ["event-admin", "contestant-admin", "user-admin", ""]
# Handlers behind login today (Config, Main.post, Photos, Status, VideoEvents):
MIN_PAGES_BEHIND_LOGIN = 9
VIEWS = Path(__file__).parents[2] / "photo_service_gui" / "views"
# Handlers that are open on purpose; every other handler must call check_login:
OPEN_HANDLERS = {
    ("main.py", "Main", "get"),  # front page, shows the guest view
    ("login.py", "Login", "get"),
    ("login.py", "Login", "post"),
    ("logout.py", "Logout", "get"),
    ("liveness.py", "Ping", "get"),
}


def token(role: str) -> str:
    """Return a token with the role, expiring in an hour (not signed: not needed)."""
    claims = {"username": "someone", "role": role, "exp": int(time.time()) + 3600}

    def part(data: dict) -> str:
        return base64.urlsafe_b64encode(json.dumps(data).encode()).decode().rstrip("=")

    return f"{part({'alg': 'HS256', 'typ': 'JWT'})}.{part(claims)}.signature"


def session_cookie(role: str, key: bytes | None = None) -> str:
    """Return an encrypted session cookie for a logged-in user, as the GUI makes it."""
    data = {
        "name": "someone",
        "loggedin": True,
        "token": token(role),
        "role": role,
        "token_received_at": time.time(),
    }
    payload = json.dumps({"created": int(time.time()), "session": data})
    fernet = Fernet(base64.urlsafe_b64encode(key or _fernet_secret_key()))
    return fernet.encrypt(payload.encode()).decode()


def location(resp: Any) -> tuple[str, dict[str, str]]:
    """Path and query parameters of a redirect."""
    url = urlsplit(resp.headers["Location"])
    return url.path, {k: v[0] for k, v in parse_qs(url.query).items()}


async def get(client: Any, page: str, cookie: str) -> Any:
    """Get the page with the session cookie, without following redirects."""
    client.session.cookie_jar.update_cookies({COOKIE: cookie})
    return await client.get(page, allow_redirects=False)


@pytest.mark.integration
@pytest.mark.parametrize("page", PROTECTED_PAGES)
@pytest.mark.parametrize("role", ROLES_WITHOUT_PHOTO_RIGHTS)
async def test_role_without_photo_rights_is_sent_to_login(
    client: Any, page: str, role: str,
) -> None:
    """Should send the user to the login page with a message."""
    resp = await get(client, page, session_cookie(role))
    assert resp.status == HTTPStatus.SEE_OTHER
    assert location(resp) == ("/login", {"informasjon": NO_ACCESS})


@pytest.mark.integration
@pytest.mark.parametrize("page", PROTECTED_PAGES)
@pytest.mark.parametrize("role", PHOTO_ROLES)
async def test_role_with_photo_rights_gets_past_login(
    client: Any, page: str, role: str,
) -> None:
    """Should not send the user to the login page.

    The backend services are not running, so the page may fail further on,
    but that is not about access.
    """
    resp = await get(client, page, session_cookie(role))
    if resp.status == HTTPStatus.SEE_OTHER:
        assert location(resp)[0] != "/login"


@pytest.mark.integration
@pytest.mark.parametrize("page", PROTECTED_PAGES)
async def test_cookie_made_with_another_key_is_not_accepted(
    client: Any, page: str,
) -> None:
    """Should treat a forged admin session as not logged in."""
    other_key = base64.urlsafe_b64decode(Fernet.generate_key())
    forged = session_cookie("admin", key=other_key)
    resp = await get(client, page, forged)
    assert resp.status == HTTPStatus.SEE_OTHER
    assert location(resp) == ("/login", {"informasjon": LOGIN_REQUIRED})


async def _login_as(client: Any, monkeypatch: pytest.MonkeyPatch, role: str) -> Any:
    """Log in through the login page, with user-service answering for the role."""

    async def fake_login(_: Any, username: str, __: str, cookiestorage: Session) -> int:
        store_token(cookiestorage, token(role))
        cookiestorage["name"] = username
        cookiestorage["loggedin"] = True
        return HTTPStatus.OK

    monkeypatch.setattr(UserAdapter, "login", fake_login)
    return await client.post(
        "/login?action=login",
        data={"username": "someone", "password": "pw"},
        allow_redirects=False,
    )


@pytest.mark.integration
@pytest.mark.parametrize("role", ROLES_WITHOUT_PHOTO_RIGHTS)
async def test_login_with_role_without_photo_rights(
    client: Any, monkeypatch: pytest.MonkeyPatch, role: str,
) -> None:
    """Should show the message on the login page, and not log the user in."""
    resp = await _login_as(client, monkeypatch, role)
    assert resp.status == HTTPStatus.OK
    assert NO_ACCESS in await resp.text()

    resp = await client.get(PROTECTED_PAGES[0], allow_redirects=False)
    assert location(resp) == ("/login", {"informasjon": LOGIN_REQUIRED})


@pytest.mark.integration
@pytest.mark.parametrize("role", PHOTO_ROLES)
async def test_login_with_photo_role(
    client: Any, monkeypatch: pytest.MonkeyPatch, role: str,
) -> None:
    """Should log the user in and go to the front page."""
    resp = await _login_as(client, monkeypatch, role)
    assert resp.status == HTTPStatus.SEE_OTHER
    assert location(resp) == ("/", {"informasjon": "Innlogget!"})

    resp = await client.get(PROTECTED_PAGES[0], allow_redirects=False)
    if resp.status == HTTPStatus.SEE_OTHER:
        assert location(resp)[0] != "/login"


@pytest.mark.integration
@pytest.mark.parametrize("role", [*ROLES_WITHOUT_PHOTO_RIGHTS, *PHOTO_ROLES])
async def test_open_pages_show_guest_without_photo_role(
    monkeypatch: pytest.MonkeyPatch, role: str,
) -> None:
    """Should show a user without a photo role as a guest on the open pages."""
    session = Session(
        None,
        data={"created": int(time.time()), "session": {
            "name": "someone", "loggedin": True, "token": token(role), "role": role,
        }},
        new=False,
    )

    async def fake_get_session(_: Any) -> Session:
        return session

    monkeypatch.setattr(utils, "get_session", fake_get_session)

    class View:
        request = None

    user = await check_login_open(View())
    assert user["loggedin"] is (role in PHOTO_ROLES)


@pytest.mark.integration
def test_every_page_behind_login_calls_check_login() -> None:
    """Should fail if a view handler is added or changed without check_login."""
    handlers = set()
    for module in VIEWS.glob("*.py"):
        tree = ast.parse(module.read_text(encoding="utf-8"))
        for cls in (n for n in tree.body if isinstance(n, ast.ClassDef)):
            for fn in cls.body:
                if not isinstance(fn, ast.AsyncFunctionDef | ast.FunctionDef):
                    continue
                if fn.name not in ("get", "post", "put", "delete", "patch"):
                    continue
                key = (module.name, cls.name, fn.name)
                handlers.add(key)
                calls = {
                    n.func.id
                    for n in ast.walk(fn)
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)
                }
                if key not in OPEN_HANDLERS:
                    assert "check_login" in calls, f"{key} does not call check_login"
    assert handlers >= OPEN_HANDLERS, "an open handler in the list no longer exists"
    assert len(handlers - OPEN_HANDLERS) >= MIN_PAGES_BEHIND_LOGIN


@pytest.mark.integration
def test_photo_roles() -> None:
    """Should give access to exactly the roles in the role model."""
    assert sorted(utils.PHOTO_ROLES) == PHOTO_ROLES
