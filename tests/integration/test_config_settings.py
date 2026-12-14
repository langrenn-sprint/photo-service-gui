"""Integration test cases for reading and saving settings.

See langrenn-sprint/result-service-gui#236.

Reading a setting must not write: only admin may save settings in
photo-service, so a write while reading gives other users 403. A setting that
is not saved for the event gives the default from global_settings.json.
Saving a setting that is not saved yet creates it with the new value.

The adapter talks to a fake photo-service, so the tests do not need a
running photo-service.
"""

import json
from http import HTTPStatus
from pathlib import Path
from typing import Any

import pytest
from aiohttp import web

from photo_service_gui.adapters import ConfigAdapter
from photo_service_gui.adapters.config_adapter import with_defaults

EVENT_ID = "e1"
DEFAULTS = json.loads(Path("photo_service_gui/config/global_settings.json").read_text())


class FakePhotoService:

    """Settings in memory, answering like photo-service."""

    def __init__(self) -> None:
        """Start with no saved settings and no writes."""
        self.settings: dict[
            tuple[str, str], str | int | float | bool | list | dict,
        ] = {}
        self.writes: list[tuple[str, dict]] = []

    async def get_config(self, request: web.Request) -> web.Response:
        """GET /config: the setting, or 404 if it is not saved."""
        key = (request.query["eventId"], request.query["key"])
        if key not in self.settings:
            return web.json_response({"detail": "not found"}, status=404)
        value = self.settings[key]
        return web.json_response({"event_id": key[0], "key": key[1], "value": value})

    async def get_all_configs(self, request: web.Request) -> web.Response:
        """GET /configs: the settings saved for the event."""
        event_id = request.query.get("eventId", "")
        return web.json_response(
            [
                {"event_id": e, "key": k, "value": v}
                for (e, k), v in self.settings.items()
                if e == event_id
            ],
        )

    async def create_config(self, request: web.Request) -> web.Response:
        """POST /config: save a new setting."""
        body = await request.json()
        self.writes.append(("POST", body))
        self.settings[(body["event_id"], body["key"])] = body["value"]
        return web.Response(status=201, headers={"Location": "/config/c1"})

    async def update_config(self, request: web.Request) -> web.Response:
        """PUT /config: change a saved setting, or 404 if it is not saved."""
        body = await request.json()
        self.writes.append(("PUT", body))
        key = (body["event_id"], body["key"])
        if key not in self.settings:
            return web.json_response({"detail": "not found"}, status=404)
        self.settings[key] = body["value"]
        return web.Response(status=204)


@pytest.fixture
async def photo_service(
    aiohttp_server: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> FakePhotoService:
    """Run a fake photo-service, and point the adapter to it."""
    fake = FakePhotoService()
    app = web.Application()
    app.router.add_get("/config", fake.get_config)
    app.router.add_get("/configs", fake.get_all_configs)
    app.router.add_post("/config", fake.create_config)
    app.router.add_put("/config", fake.update_config)
    server = await aiohttp_server(app)
    monkeypatch.setattr(
        "photo_service_gui.adapters.config_adapter.PHOTO_SERVICE_URL",
        str(server.make_url("")).rstrip("/"),
    )
    return fake


# --- Reading ---------------------------------------------------------------------


@pytest.mark.integration
async def test_get_saved_setting(photo_service: FakePhotoService) -> None:
    """A saved setting is returned, with no write."""
    photo_service.settings[(EVENT_ID, "VIDEO_CLIP_DURATION")] = "123"
    assert await ConfigAdapter().get_config("t", EVENT_ID, "VIDEO_CLIP_DURATION") == (
        "123"
    )
    assert photo_service.writes == []


@pytest.mark.integration
async def test_get_missing_setting_gives_default_without_saving(
    photo_service: FakePhotoService,
) -> None:
    """A setting that is not saved gives the default, and is not saved."""
    adapter = ConfigAdapter()
    assert (
        await adapter.get_config("t", EVENT_ID, "VIDEO_STORAGE_MODE")
        == (DEFAULTS["VIDEO_STORAGE_MODE"])
    )
    assert await adapter.get_config_int("t", EVENT_ID, "VIDEO_CLIP_DURATION") == (
        int(DEFAULTS["VIDEO_CLIP_DURATION"])
    )
    assert photo_service.writes == []
    assert photo_service.settings == {}


@pytest.mark.integration
@pytest.mark.parametrize("saved", [False, True])
@pytest.mark.parametrize("encoded", [False, True])
async def test_list_setting_accepts_native_and_json_values(
    photo_service: FakePhotoService,
    monkeypatch: pytest.MonkeyPatch,
    *,
    saved: bool,
    encoded: bool,
) -> None:
    """Native defaults and saved JSON lists must both work without writes."""
    key = "VIDEO_ANALYTICS_DEFAULT_IMAGE_SIZES"
    expected = ["480x640", "736x1280"]
    value = json.dumps(expected) if encoded else expected
    if saved:
        photo_service.settings[(EVENT_ID, key)] = value
    else:
        monkeypatch.setattr(
            "photo_service_gui.adapters.config_adapter.default_settings",
            lambda: {key: value},
        )
    adapter = ConfigAdapter()
    assert await adapter.get_config_list("t", EVENT_ID, key) == expected
    assert await adapter.get_config("t", EVENT_ID, key) == json.dumps(expected)
    assert photo_service.writes == []


@pytest.mark.integration
@pytest.mark.parametrize("saved", [False, True])
async def test_numeric_setting_is_returned_as_text(
    photo_service: FakePhotoService,
    *,
    saved: bool,
) -> None:
    """Numeric defaults and saved numbers follow the get_config text contract."""
    key = "VIDEO_CLIP_DURATION"
    if saved:
        photo_service.settings[(EVENT_ID, key)] = DEFAULTS[key]
    assert await ConfigAdapter().get_config("t", EVENT_ID, key) == str(DEFAULTS[key])
    assert photo_service.writes == []


@pytest.mark.integration
async def test_get_unknown_setting(photo_service: FakePhotoService) -> None:
    """An unknown setting is an error, with no write."""
    with pytest.raises(web.HTTPBadRequest) as e:
        await ConfigAdapter().get_config("t", EVENT_ID, "NO_SUCH_SETTING")
    assert "Fant ikke innstillingen NO_SUCH_SETTING" in e.value.reason
    assert photo_service.writes == []


# --- Saving ----------------------------------------------------------------------


@pytest.mark.integration
async def test_update_saved_setting(photo_service: FakePhotoService) -> None:
    """A saved setting is changed with PUT."""
    photo_service.settings[(EVENT_ID, "VIDEO_CODEC")] = "False"
    result = await ConfigAdapter().update_config("t", EVENT_ID, "VIDEO_CODEC", "True")
    assert result == "204"
    assert photo_service.settings[(EVENT_ID, "VIDEO_CODEC")] == "True"
    assert [method for method, _ in photo_service.writes] == ["PUT"]


@pytest.mark.integration
async def test_update_missing_setting_saves_the_new_value(
    photo_service: FakePhotoService,
) -> None:
    """The first save of a setting stores the new value, not the default."""
    new_value = f"not-the-default-{DEFAULTS['VIDEO_STORAGE_MODE']}"
    result = await ConfigAdapter().update_config(
        "t",
        EVENT_ID,
        "VIDEO_STORAGE_MODE",
        new_value,
    )
    assert result == "201"
    assert photo_service.settings == {(EVENT_ID, "VIDEO_STORAGE_MODE"): new_value}
    assert await ConfigAdapter().get_config("t", EVENT_ID, "VIDEO_STORAGE_MODE") == (
        new_value
    )


@pytest.mark.integration
async def test_update_unknown_setting(photo_service: FakePhotoService) -> None:
    """An unknown setting is rejected, and nothing is created."""
    with pytest.raises(web.HTTPBadRequest) as e:
        await ConfigAdapter().update_config("t", EVENT_ID, "NO_SUCH_SETTING", "x")
    assert "Fant ikke innstillingen NO_SUCH_SETTING" in e.value.reason
    assert [method for method, _ in photo_service.writes] == ["PUT"]
    assert photo_service.settings == {}


# --- All settings on the settings page (follow-up) --------------------------------


@pytest.mark.integration
def test_with_defaults() -> None:
    """All known settings, with saved values where saved, then other saved ones."""
    saved = [
        {"event_id": EVENT_ID, "key": "VIDEO_STORAGE_MODE", "value": "saved"},
        {"event_id": EVENT_ID, "key": "NOT_IN_DEFAULTS", "value": "extra"},
    ]
    settings = with_defaults(saved)
    assert [s["key"] for s in settings] == [*DEFAULTS, "NOT_IN_DEFAULTS"]
    by_key = {s["key"]: s for s in settings}
    assert by_key["VIDEO_STORAGE_MODE"] == {
        "key": "VIDEO_STORAGE_MODE",
        "value": "saved",
        "is_default": False,
    }
    assert by_key["NOT_IN_DEFAULTS"]["is_default"] is False
    assert by_key["VIDEO_CLIP_DURATION"] == {
        "key": "VIDEO_CLIP_DURATION",
        "value": DEFAULTS["VIDEO_CLIP_DURATION"],
        "is_default": True,
    }


@pytest.mark.integration
async def test_settings_page_shows_all_settings(
    client: Any,
    photo_service: FakePhotoService,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A new event shows every setting, with the default, so it can be changed."""
    photo_service.settings[(EVENT_ID, "VIDEO_STORAGE_MODE")] = "saved value"
    photo_service.settings[(EVENT_ID, "NOT_IN_DEFAULTS")] = "extra"

    async def fake_check_login(*_: Any) -> dict:
        return {"name": "tester", "loggedin": True, "token": "t"}

    async def fake_get_event(*_: Any) -> dict:
        return {
            "id": EVENT_ID,
            "name": "Test",
            "date_of_event": "2026-11-06",
            "organiser": "Lyn Ski",
        }

    async def fake_srt_streams() -> list:
        return []

    async def fake_service_instances(*_: Any) -> list:
        return []

    views = "photo_service_gui.views.config"
    monkeypatch.setattr(f"{views}.check_login", fake_check_login)
    monkeypatch.setattr(f"{views}.get_event", fake_get_event)
    monkeypatch.setattr(f"{views}.get_srt_streams", fake_srt_streams)
    monkeypatch.setattr(
        f"{views}.ServiceInstanceAdapter.get_all_service_instances",
        fake_service_instances,
    )

    resp = await client.get(f"/config?event_id={EVENT_ID}&action=edit")
    assert resp.status == HTTPStatus.OK
    text = await resp.text()
    for key in DEFAULTS:
        assert f'name="key" value="{key}"' in text
    assert 'name="key" value="NOT_IN_DEFAULTS"' in text
    assert text.count("name=update_one") == len(DEFAULTS) + 1
    assert text.count(">(standard)</i>") == len(DEFAULTS) - 1
    assert 'value="saved value"' in text
