"""Exercise remote refresh ordering with in-memory HA and transport objects."""

import asyncio
import importlib.util
import sys
from dataclasses import replace
from pathlib import Path
from types import ModuleType, SimpleNamespace
from unittest.mock import AsyncMock, Mock

import pytest


@pytest.fixture
def provider(monkeypatch):
    def module(name, **attributes):
        value = ModuleType(name)
        vars(value).update(attributes)
        monkeypatch.setitem(sys.modules, name, value)

    session = SimpleNamespace(
        post=AsyncMock(return_value=SimpleNamespace(status=200, json=AsyncMock(return_value={}))),
        get=AsyncMock(),
    )
    module("aiohttp", ClientError=OSError)
    module("homeassistant")
    module("homeassistant.core", HomeAssistant=object)
    module("homeassistant.config_entries", ConfigEntry=object)
    module(
        "homeassistant.helpers",
        aiohttp_client=SimpleNamespace(async_get_clientsession=lambda hass: session),
    )
    path = Path(__file__).parents[1] / "custom_components/chatgpt_usage/api.py"
    name = "custom_components.chatgpt_usage._fixture_provider"
    spec = importlib.util.spec_from_file_location(name, path)
    api = importlib.util.module_from_spec(spec)
    monkeypatch.setitem(sys.modules, name, api)
    spec.loader.exec_module(api)
    original = api.OpenAICredentials("fixture", "fixture", "fixture", 0, "workspace", "user")
    rotated = replace(original, refresh_token="rotated", expires_at=9999999999)
    api.credentials_from_token_response = Mock(return_value=rotated)
    entry = SimpleNamespace(data={"other": 1, **api.credentials_to_entry_data(original)})
    save = Mock(side_effect=lambda entry, data: setattr(entry, "data", data))
    hass = SimpleNamespace(config_entries=SimpleNamespace(async_update_entry=save))
    client = api.RemoteOpenAIProvider(hass, entry)
    return api, client, session, save, rotated


@pytest.mark.parametrize("status", [429, 503])
def test_rotated_session_saved_before_failed_usage_read(provider, status):
    api, client, session, save, rotated = provider
    session.get.return_value = SimpleNamespace(
        status=status, headers={"Retry-After": "3600"}, json=AsyncMock(return_value={})
    )
    expected = api.ProviderRateLimited if status == 429 else api.ProviderConnectionError
    with pytest.raises(expected) as error:
        asyncio.run(client.async_get_usage())
    save.assert_called_once()
    assert api.credentials_from_entry(client.entry) == rotated
    assert client.entry.data["other"] == 1
    if status == 429:
        assert error.value.retry_after == 3600


def test_cancelled_usage_read_preserves_rotation(provider):
    api, client, session, save, rotated = provider
    session.get.side_effect = asyncio.CancelledError()
    with pytest.raises(asyncio.CancelledError):
        asyncio.run(client.async_get_usage())
    save.assert_called_once()
    assert api.credentials_from_entry(client.entry) == rotated


def test_no_late_overwrite_during_reauthentication(provider):
    api, client, session, save, rotated = provider

    async def change_entry(**kwargs):
        client.entry.data = api.credentials_to_entry_data(replace(rotated, user_id="other"))
        return {}

    session.post.return_value.json.side_effect = change_entry
    with pytest.raises(api.ProviderError):
        asyncio.run(client.async_get_usage())
    save.assert_not_called()
    session.get.assert_not_called()


def test_reject_changed_identity(provider):
    api, client, session, save, rotated = provider
    api.credentials_from_token_response.return_value = replace(rotated, user_id="other")
    with pytest.raises(api.ProviderAuthError):
        asyncio.run(client.async_get_usage())
    save.assert_not_called()
    session.get.assert_not_called()
