"""Tests for the config flow."""

import aiohttp
import pytest

from custom_components.labelwerk.api import normalize_url

from .conftest import ABOUT, API, URL

INPUT = {"url": "labelwerk.test:8080/", "verify_ssl": True}


async def _start(hass):
    return await hass.config_entries.flow.async_init(
        "labelwerk", context={"source": "user"}
    )


async def test_user(hass, server) -> None:
    """The address is tidied and the entry created."""
    flow = await _start(hass)
    assert flow["type"] == "form"
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], INPUT)
    assert result["type"] == "create_entry"
    assert result["data"] == {"url": URL, "verify_ssl": True}
    await hass.async_block_till_done()


@pytest.mark.parametrize(
    ("answer", "errors"),
    [
        ({"exc": aiohttp.ClientError()}, {"base": "cannot_connect"}),
        ({"exc": TimeoutError()}, {"base": "cannot_connect"}),
        ({"text": "<html>"}, {"base": "unsupported"}),
        ({"json": {"name": "Other"}}, {"base": "unsupported"}),
        (
            {"status": 401, "json": {"error": "no", "code": "token"}},
            {"api_token": "invalid_auth"},
        ),
        (
            {"status": 403, "json": {"error": "no", "code": "token-needed"}},
            {"api_token": "invalid_auth"},
        ),
        (
            {"status": 502, "json": {"error": "no", "code": "print-server"}},
            {"base": "unknown"},
        ),
    ],
)
async def test_errors(hass, aioclient_mock, answer, errors) -> None:
    """Each failure has its message, and the form can be sent again."""
    aioclient_mock.get(API, **answer)
    flow = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], INPUT)
    assert result["type"] == "form"
    assert result["errors"] == errors

    aioclient_mock.clear_requests()
    aioclient_mock.get(API, json=ABOUT)
    aioclient_mock.get(f"{API}/printers", json={"printers": []})
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], INPUT)
    assert result["type"] == "create_entry"
    await hass.async_block_till_done()


async def test_already_configured(hass, entry) -> None:
    """The same server is not set up twice."""
    flow = await _start(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], INPUT)
    assert result["reason"] == "already_configured"


async def test_reauth(hass, entry, server) -> None:
    """A new token is stored and sent."""
    flow = await entry.start_reauth_flow(hass)
    result = await hass.config_entries.flow.async_configure(
        flow["flow_id"], {"api_token": "test-token"}
    )
    assert result["reason"] == "reauth_successful"
    await hass.async_block_till_done()
    assert entry.data["api_token"] == "test-token"
    assert server.mock_calls[-1][3]["Authorization"] == "Bearer test-token"


async def test_reconfigure_removes_token(hass, entry) -> None:
    """An emptied token is gone."""
    hass.config_entries.async_update_entry(
        entry, data={**entry.data, "api_token": "old"}
    )
    flow = await entry.start_reconfigure_flow(hass)
    result = await hass.config_entries.flow.async_configure(flow["flow_id"], INPUT)
    assert result["reason"] == "reconfigure_successful"
    await hass.async_block_till_done()
    assert "api_token" not in entry.data


@pytest.mark.parametrize("value", ["ftp://x", "http://", "", "http://a:b@host"])
def test_bad_url(value) -> None:
    """These are no server addresses."""
    with pytest.raises(ValueError):
        normalize_url(value)
