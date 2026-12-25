"""Fixtures for the Labelwerk tests."""

import copy

import pytest
from pytest_homeassistant_custom_component.common import MockConfigEntry

URL = "http://labelwerk.test:8080"
API = f"{URL}/api/v1"
ABOUT = {"name": "Labelwerk", "version": "0.4.0", "api": "v1", "tokenNeeded": False}
USB = {
    "id": "/dev/usb/lp0",
    "name": "QL-700",
    "connection": "usb",
    "model": "ql-700",
    "ready": True,
    "problems": [],
    "roll": {
        "id": "dk-22205",
        "name": "DK-22205",
        "kind": "continuous",
        "widthMm": 62,
        "lengthMm": None,
        "blackAndRed": False,
    },
}
NETWORK = {
    "id": "tcp://192.168.1.50",
    "name": "Office",
    "connection": "network",
    "model": None,
    "note": "This printer cannot be asked which roll it holds",
}


@pytest.fixture(autouse=True)
def _custom(enable_custom_integrations):
    """Let Home Assistant load the integration."""


@pytest.fixture
def server(aioclient_mock):
    """Answer like a Labelwerk server; change `printers` to change its state."""
    aioclient_mock.printers = [copy.deepcopy(USB), copy.deepcopy(NETWORK)]
    aioclient_mock.get(API, json=ABOUT)
    aioclient_mock.get(f"{API}/printers", json={"printers": aioclient_mock.printers})
    return aioclient_mock


@pytest.fixture
async def entry(hass, server):
    """Set up the integration."""
    entry = MockConfigEntry(
        domain="labelwerk", title="Labelwerk", data={"url": URL, "verify_ssl": True}
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry
