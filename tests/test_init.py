"""Tests for set-up, entities and actions."""

import base64

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.labelwerk.diagnostics import async_get_config_entry_diagnostics
from homeassistant.config_entries import ConfigEntryState
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import device_registry as dr, entity_registry as er

from .conftest import ABOUT, API, URL

PROBLEM = "binary_sensor.ql_700_problem"
ROLL = "sensor.ql_700_roll"
PREVIEW = "image.labelwerk_label_preview"
PRINTED = {"ok": True, "outcome": "printed", "copies": 1}


def _device(hass, entry, printer_id):
    return (
        dr.async_get(hass)
        .async_get_device_by_identifier(
            ("labelwerk", f"{entry.entry_id}_{printer_id}"), entry.entry_id
        )
        .id
    )


def _sent(server):
    return [call[2] for call in server.mock_calls if call[0].upper() == "POST"]


async def _call(hass, service, **data):
    return await hass.services.async_call(
        "labelwerk", service, data, blocking=True, return_response=True
    )


async def test_entities(hass, entry, server) -> None:
    """States follow the server, printers come and go."""
    assert hass.states.get(PROBLEM).state == "off"
    assert hass.states.get(ROLL).state == "DK-22205"
    assert hass.states.get(ROLL).attributes["width_mm"] == 62
    assert hass.states.get("binary_sensor.office_problem").state == "off"
    assert hass.states.get("sensor.office_roll") is None
    assert hass.states.get(PREVIEW).state == "unknown"

    usb = server.printers[0]
    usb.update(ready=False, problems=["The cover is open"], roll=None)
    server.clear_requests()
    server.get(f"{API}/printers", json={"printers": [usb]})
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(PROBLEM).state == "on"
    assert hass.states.get(PROBLEM).attributes["problems"] == ["The cover is open"]
    assert hass.states.get(ROLL).state == "unknown"
    assert hass.states.get("binary_sensor.office_problem").state == "unavailable"

    server.clear_requests()
    server.get(
        f"{API}/printers",
        json={"printers": [{**usb, "id": "/dev/usb/lp1", "name": "B"}]},
    )
    await entry.runtime_data.async_refresh()
    await hass.async_block_till_done()
    assert hass.states.get(PROBLEM).state == "unavailable"
    assert hass.states.get("binary_sensor.b_problem").state == "on"


async def test_unload_and_unique_ids(hass, entry) -> None:
    """The entry unloads and leaves its entities registered."""
    assert (
        len(er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)) == 4
    )
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED
    with pytest.raises(ServiceValidationError, match="No Labelwerk server"):
        await _call(hass, "print_label", text="x")


async def test_print(hass, entry, server) -> None:
    """Fields get the names of the API, and the label is sent once."""
    server.post(f"{API}/print", json=PRINTED)
    result = await _call(
        hass, "print_label", title="Jam", font_size_mm=8, copies=2, barcode_type="ean8"
    )
    assert result == PRINTED
    assert _sent(server) == [
        {"title": "Jam", "fontSizeMm": 8.0, "copies": 2, "barcodeType": "ean8"}
    ]


async def test_print_on_device(hass, entry, server) -> None:
    """A chosen device names the printer; the server itself names none."""
    server.post(f"{API}/print", json=PRINTED)
    await _call(
        hass,
        "print_label",
        text="x",
        device_id=_device(hass, entry, "tcp://192.168.1.50"),
    )
    assert _sent(server)[-1]["printer"] == "tcp://192.168.1.50"
    hub = dr.async_get(hass).async_get_device_by_identifier(
        ("labelwerk", entry.entry_id), entry.entry_id
    )
    await _call(hass, "print_label", text="x", device_id=hub.id)
    assert "printer" not in _sent(server)[-1]
    with pytest.raises(ServiceValidationError, match="no printer"):
        await _call(hass, "print_label", text="x", device_id="nope")


async def test_empty_label(hass, entry, server) -> None:
    """An empty label never reaches the server."""
    with pytest.raises(ServiceValidationError, match="empty"):
        await _call(hass, "print_label", title="  ")
    assert not _sent(server)


@pytest.mark.parametrize(
    ("answer", "error", "message"),
    [
        (
            {"status": 400, "json": {"error": "Unknown roll", "code": "unknown-roll"}},
            ServiceValidationError,
            "Unknown roll",
        ),
        (
            {"status": 409, "json": {"error": "Cover open", "code": "x"}},
            HomeAssistantError,
            "Cover open",
        ),
        ({"exc": TimeoutError()}, HomeAssistantError, "may have been printed"),
    ],
)
async def test_print_fails(hass, entry, server, answer, error, message) -> None:
    """The user reads what is wrong, and nothing is sent twice."""
    server.post(f"{API}/print", **answer)
    with pytest.raises(error, match=message):
        await _call(hass, "print_label", text="x")
    assert len(_sent(server)) == 1


async def test_token_refused(hass, entry, server) -> None:
    """A refused token asks for another one."""
    server.post(f"{API}/print", status=401, json={"error": "no", "code": "token"})
    with pytest.raises(HomeAssistantError, match="API token"):
        await _call(hass, "print_label", text="x")
    await hass.async_block_till_done()
    assert hass.config_entries.flow.async_progress()[0]["context"]["source"] == "reauth"


async def test_preview(hass, entry, server, hass_client) -> None:
    """The preview is shown by the image entity."""
    picture = b"\x89PNG test"
    server.post(
        f"{API}/preview?format=json",
        json={"label": {"lengthMm": 40}, "image": base64.b64encode(picture).decode()},
    )
    result = await _call(hass, "preview_label", text="x")
    assert result == {"label": {"lengthMm": 40}}
    await hass.async_block_till_done()
    assert hass.states.get(PREVIEW).state != "unknown"
    client = await hass_client()
    response = await client.get(f"/api/image_proxy/{PREVIEW}")
    assert await response.read() == picture


async def test_two_servers(hass, entry, server) -> None:
    """With two servers the call has to say which."""
    other = "http://other.test"
    server.get(f"{other}/api/v1", json=ABOUT)
    server.get(f"{other}/api/v1/printers", json={"printers": []})
    second = MockConfigEntry(
        domain="labelwerk", data={"url": other, "verify_ssl": True}
    )
    second.add_to_hass(hass)
    assert await hass.config_entries.async_setup(second.entry_id)
    with pytest.raises(ServiceValidationError, match="several"):
        await _call(hass, "print_label", text="x")


async def test_server_down(hass, aioclient_mock) -> None:
    """Set-up is tried again later."""
    aioclient_mock.get(API, exc=TimeoutError())
    entry = MockConfigEntry(domain="labelwerk", data={"url": URL, "verify_ssl": True})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_diagnostics(hass, entry) -> None:
    """Address, token and names stay out of diagnostics."""
    text = str(await async_get_config_entry_diagnostics(hass, entry))
    assert "labelwerk.test" not in text
    assert "192.168.1.50" not in text
    assert "DK-22205" in text
