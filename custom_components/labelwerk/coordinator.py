"""Data update coordinator for Labelwerk."""

from typing import Any, override

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .api import LabelwerkAuthError, LabelwerkClient, LabelwerkError
from .const import DOMAIN, LOGGER, SCAN_INTERVAL

type LabelwerkConfigEntry = ConfigEntry[LabelwerkCoordinator]


class LabelwerkCoordinator(DataUpdateCoordinator[dict[str, dict[str, Any]]]):
    """Keeps the printers of one server, by their id."""

    config_entry: LabelwerkConfigEntry
    version: str | None = None
    server_device_id: str

    def __init__(
        self,
        hass: HomeAssistant,
        entry: LabelwerkConfigEntry,
        client: LabelwerkClient,
    ) -> None:
        """Initialize the coordinator."""
        super().__init__(
            hass,
            LOGGER,
            config_entry=entry,
            name=DOMAIN,
            update_interval=SCAN_INTERVAL,
        )
        self.client = client
        # The last preview, shown by the image entity
        self.preview: bytes | None = None

    @override
    async def _async_update_data(self) -> dict[str, dict[str, Any]]:
        """Ask the server for its printers."""
        try:
            if self.version is None:
                self.version = str((await self.client.about()).get("version"))
            printers = await self.client.printers()
        except LabelwerkAuthError as error:
            raise ConfigEntryAuthFailed(
                translation_domain=DOMAIN, translation_key="auth_failed"
            ) from error
        except LabelwerkError as error:
            raise UpdateFailed(
                translation_domain=DOMAIN,
                translation_key="update_failed",
                translation_placeholders={"error": str(error)},
            ) from error
        return {printer["id"]: printer for printer in printers}
