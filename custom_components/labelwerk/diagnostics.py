"""Diagnostics for Labelwerk."""

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.const import CONF_API_TOKEN, CONF_URL
from homeassistant.core import HomeAssistant

from .coordinator import LabelwerkConfigEntry


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: LabelwerkConfigEntry
) -> dict[str, Any]:
    """Return diagnostics without address and token."""
    return {
        "entry": async_redact_data(dict(entry.data), {CONF_API_TOKEN, CONF_URL}),
        "version": entry.runtime_data.version,
        # Only the printer's own id and name: those of the roll are useful
        "printers": [
            {key: value for key, value in printer.items() if key not in ("id", "name")}
            for printer in entry.runtime_data.data.values()
        ],
    }
