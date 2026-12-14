"""Application factory and HTTP server configuration."""

import base64
import binascii
import logging
import os
from logging.handlers import RotatingFileHandler
from pathlib import Path

import aiohttp_jinja2
import jinja2
from aiohttp import web
from aiohttp_session import setup
from aiohttp_session.cookie_storage import EncryptedCookieStorage
from dotenv import load_dotenv

from .views import (
    Config,
    Login,
    Logout,
    Main,
    Photos,
    Ping,
    Status,
    VideoEvents,
)

load_dotenv()
LOGGING_LEVEL = os.getenv("LOGGING_LEVEL", "INFO")
PROJECT_ROOT = Path(__file__).resolve().parent
FERNET_KEY_LENGTH_BYTES = 32
DEFAULT_SESSION_MAX_AGE_SECONDS = 3600
_FERNET_KEY_REQUIRED = "FERNET_KEY must be set to a URL-safe base64 key."
_FERNET_KEY_FORMAT = "FERNET_KEY must be a URL-safe base64-encoded 32-byte key."
_FERNET_KEY_LENGTH = "FERNET_KEY must decode to exactly 32 bytes."
_SESSION_COOKIE_FLAG = "SESSION_COOKIE_SECURE must be true or false."
_SESSION_MAX_AGE = "SESSION_MAX_AGE_SECONDS must be a positive integer."
logging.info(f"PROJECT_ROOT: {PROJECT_ROOT}")


def _fernet_secret_key() -> bytes:
    """Return a validated Fernet key from the environment."""
    encoded_key = os.getenv("FERNET_KEY", "").strip()
    if not encoded_key:
        raise RuntimeError(_FERNET_KEY_REQUIRED)
    try:
        secret_key = base64.b64decode(
            encoded_key.encode("ascii"),
            altchars=b"-_",
            validate=True,
        )
    except (binascii.Error, UnicodeEncodeError, ValueError) as error:
        raise RuntimeError(_FERNET_KEY_FORMAT) from error
    if len(secret_key) != FERNET_KEY_LENGTH_BYTES:
        raise RuntimeError(_FERNET_KEY_LENGTH)
    return secret_key


def _session_cookie_secure() -> bool:
    """Parse the secure-cookie environment flag."""
    value = os.getenv("SESSION_COOKIE_SECURE", "true").strip().lower()
    if value in {"1", "true", "yes", "on"}:
        return True
    if value in {"0", "false", "no", "off"}:
        return False
    raise RuntimeError(_SESSION_COOKIE_FLAG)


def _session_max_age() -> int:
    """Parse and validate the session lifetime."""
    value = os.getenv(
        "SESSION_MAX_AGE_SECONDS",
        str(DEFAULT_SESSION_MAX_AGE_SECONDS),
    )
    try:
        max_age = int(value)
    except ValueError as error:
        raise RuntimeError(_SESSION_MAX_AGE) from error
    if max_age <= 0:
        raise RuntimeError(_SESSION_MAX_AGE)
    return max_age


def _configure_logging() -> None:
    """Configure console and rotating error-file logging once per process."""
    logging.basicConfig(level=LOGGING_LEVEL)
    root_logger = logging.getLogger()
    root_logger.setLevel(LOGGING_LEVEL)
    log_path = Path("error.log").resolve()
    if any(
        isinstance(handler, RotatingFileHandler)
        and Path(handler.baseFilename) == log_path
        for handler in root_logger.handlers
    ):
        return

    file_handler = RotatingFileHandler(
        log_path,
        maxBytes=1024 * 1024,
        backupCount=5,
    )
    file_handler.setLevel(logging.ERROR)
    formatter = logging.Formatter("%(asctime)s - %(levelname)s - %(message)s")
    file_handler.setFormatter(formatter)
    root_logger.addHandler(file_handler)


async def create_app() -> web.Application:
    """Create the aiohttp application."""
    secret_key = _fernet_secret_key()
    app = web.Application()

    _configure_logging()
    setup(
        app,
        EncryptedCookieStorage(
            secret_key,
            max_age=_session_max_age(),
            secure=_session_cookie_secure(),
            httponly=True,
            samesite="Lax",
        ),
    )

    # Set up template path
    template_path = PROJECT_ROOT / "templates"
    aiohttp_jinja2.setup(
        app,
        enable_async=True,
        loader=jinja2.FileSystemLoader(template_path),
    )
    logging.info(f"template_path: {template_path}")

    app.add_routes(
        [
            web.view("/", Main),
            web.view("/config", Config),
            web.view("/login", Login),
            web.view("/logout", Logout),
            web.view("/ping", Ping),
            web.view("/ready", Ping),
            web.view("/photos", Photos),
            web.view("/status", Status),
            web.view("/video_events", VideoEvents),
        ],
    )
    static_dir = PROJECT_ROOT / "static"
    files_dir = PROJECT_ROOT / "files"
    logging.info(f"static_dir: {static_dir}")
    logging.info(f"files_dir: {files_dir}")

    app.router.add_static("/static/", path=static_dir, name="static")
    app.router.add_static("/files/", path=files_dir, name="files")

    return app
