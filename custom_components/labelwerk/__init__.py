"""The Labelwerk integration: print labels on Brother QL printers."""

from homeassistant.const import CONF_API_TOKEN, CONF_URL, CONF_VERIFY_SSL, Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.typing import ConfigType

from .api import LabelwerkClient
from .const import DOMAIN
from .coordinator import LabelwerkConfigEntry, LabelwerkCoordinator
from .services import async_setup_services

PLATFORMS = [Platform.BINARY_SENSOR, Platform.IMAGE, Platform.SENSOR]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Register the actions."""
    async_setup_services(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: LabelwerkConfigEntry) -> None:
    """Set up a Labelwerk server."""
    client = LabelwerkClient(
        async_get_clientsession(hass, verify_ssl=entry.data[CONF_VERIFY_SSL]),
        entry.data[CONF_URL],
        entry.data.get(CONF_API_TOKEN),
    )
    coordinator = LabelwerkCoordinator(hass, entry, client)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator

    # The printers hang below the server, so it has to be there first
    device = dr.async_get(hass).async_get_or_create(
        config_entry_id=entry.entry_id,
        identifiers={(DOMAIN, entry.entry_id)},
        entry_type=dr.DeviceEntryType.SERVICE,
        name=entry.title,
        manufacturer="Labelwerk",
        sw_version=coordinator.version,
        configuration_url=entry.data[CONF_URL],
    )
    coordinator.server_device_id = device.id
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)


async def async_unload_entry(hass: HomeAssistant, entry: LabelwerkConfigEntry) -> None:
    """Unload a Labelwerk server."""
    await hass.config_entries.async_unload_platforms_or_raise(entry, PLATFORMS)
