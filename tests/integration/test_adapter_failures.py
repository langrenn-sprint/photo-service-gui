"""Regression tests for failed reads and event import payloads."""

from http import HTTPStatus
from typing import Any

import pytest
from aiohttp import web

from photo_service_gui.adapters import AlbumsAdapter, EventsAdapter, PhotosAdapter

pytestmark = pytest.mark.integration


@pytest.mark.parametrize(
    ("resource", "method"),
    [
        ("events", "get_all_events"),
        ("albums", "get_all_albums"),
        ("photos", "get_all_photos"),
        ("photos", "get_photos_by_race_id"),
        ("photos", "get_photos_by_raceclass"),
    ],
)
@pytest.mark.parametrize("json_error", [False, True])
async def test_failed_list_read_raises(
    aiohttp_server: Any,
    monkeypatch: pytest.MonkeyPatch,
    resource: str,
    method: str,
    *,
    json_error: bool,
) -> None:
    """Backend errors must not masquerade as empty collections."""
    async def fail(_: web.Request) -> web.Response:
        if json_error:
            return web.json_response(
                {"detail": "Database unavailable"},
                status=HTTPStatus.INTERNAL_SERVER_ERROR,
            )
        return web.Response(
            text="Internal Server Error",
            status=HTTPStatus.INTERNAL_SERVER_ERROR,
        )

    app = web.Application()
    app.router.add_get(f"/{resource}", fail)
    server = await aiohttp_server(app)
    base_url = str(server.make_url("")).rstrip("/")
    monkeypatch.setattr(
        "photo_service_gui.adapters.events_adapter.EVENT_SERVICE_URL", base_url,
    )
    for module in ("albums_adapter", "photos_adapter"):
        monkeypatch.setattr(
            f"photo_service_gui.adapters.{module}.PHOTO_SERVICE_URL", base_url,
        )
    calls = {
        "get_all_events": lambda: EventsAdapter().get_all_events("token"),
        "get_all_albums": lambda: AlbumsAdapter().get_all_albums("token", "e1"),
        "get_all_photos": lambda: PhotosAdapter().get_all_photos("token", "e1"),
        "get_photos_by_race_id": lambda: PhotosAdapter().get_photos_by_race_id(
            "token", "r1",
        ),
        "get_photos_by_raceclass": lambda: PhotosAdapter().get_photos_by_raceclass(
            "token", "e1", "Senior",
        ),
    }
    with pytest.raises(web.HTTPBadRequest, match="500"):
        await calls[method]()


async def test_sync_stops_when_local_events_cannot_be_read(
    aiohttp_server: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A broken local list must stop sync before the remote server is read."""
    remote_calls = []

    async def local_failure(_: web.Request) -> web.Response:
        return web.Response(status=HTTPStatus.INTERNAL_SERVER_ERROR)

    async def remote_events(_: web.Request) -> web.Response:
        remote_calls.append(True)
        return web.json_response([])

    app = web.Application()
    app.router.add_get("/events", local_failure)
    app.router.add_get("/remote/", remote_events)
    server = await aiohttp_server(app)
    monkeypatch.setattr(
        "photo_service_gui.adapters.events_adapter.EVENT_SERVICE_URL",
        str(server.make_url("")).rstrip("/"),
    )
    with pytest.raises(web.HTTPBadRequest, match="500"):
        await EventsAdapter().sync_events("token", str(server.make_url("/remote")))
    assert not remote_calls


@pytest.mark.parametrize("operation", ["create", "update", "sync"])
@pytest.mark.parametrize("webpage", ["", "  ", None, "https://example.org"])
async def test_event_writes_normalize_empty_webpage(
    aiohttp_server: Any,
    monkeypatch: pytest.MonkeyPatch,
    operation: str,
    webpage: str | None,
) -> None:
    """Empty URLs are absent or null, valid URLs and the caller stay unchanged."""
    event = {"id": "e1", "name": "Test", "webpage": webpage}
    payloads = []

    async def list_events(_: web.Request) -> web.Response:
        return web.json_response([])

    async def remote_events(_: web.Request) -> web.Response:
        return web.json_response([event])

    async def write_event(request: web.Request) -> web.Response:
        payloads.append(await request.json())
        if request.method == "POST":
            return web.Response(
                status=HTTPStatus.CREATED, headers={"Location": "/events/e1"},
            )
        return web.Response(status=HTTPStatus.NO_CONTENT)

    app = web.Application()
    app.router.add_get("/events", list_events)
    app.router.add_get("/remote/", remote_events)
    app.router.add_post("/events", write_event)
    app.router.add_put("/events/e1", write_event)
    server = await aiohttp_server(app)
    monkeypatch.setattr(
        "photo_service_gui.adapters.events_adapter.EVENT_SERVICE_URL",
        str(server.make_url("")).rstrip("/"),
    )
    adapter = EventsAdapter()
    if operation == "create":
        await adapter.create_event("token", event)
    elif operation == "update":
        await adapter.update_event("token", "e1", event)
    else:
        await adapter.sync_events("token", str(server.make_url("/remote")))

    assert len(payloads) == 1
    expected_webpage = webpage if webpage and webpage.strip() else None
    assert payloads[0].get("webpage") == expected_webpage
    assert event["webpage"] == webpage
