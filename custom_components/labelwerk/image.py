"""Image entity for Labelwerk: the last label preview."""

from typing import override

from homeassistant.components.image import ImageEntity
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.dispatcher import async_dispatcher_connect
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.util import dt as dt_util

from .const import DOMAIN
from .coordinator import LabelwerkConfigEntry

PARALLEL_UPDATES = 0


def preview_signal(entry_id: str) -> str:
    """Return the signal sent when there is a new preview."""
    return f"{DOMAIN}_preview_{entry_id}"


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LabelwerkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the image entity."""
    async_add_entities([LabelwerkPreviewImage(hass, entry)])


class LabelwerkPreviewImage(ImageEntity):
    """The label drawn by the last call of labelwerk.preview_label."""

    _attr_has_entity_name = True
    _attr_translation_key = "preview"
    _attr_content_type = "image/png"
    _attr_should_poll = False

    def __init__(self, hass: HomeAssistant, entry: LabelwerkConfigEntry) -> None:
        """Initialize the entity."""
        super().__init__(hass)
        self._entry = entry
        self._attr_unique_id = f"{entry.entry_id}_preview"
        self._attr_device_info = DeviceInfo(identifiers={(DOMAIN, entry.entry_id)})

    @override
    async def async_added_to_hass(self) -> None:
        """Wait for previews."""
        await super().async_added_to_hass()
        self.async_on_remove(
            async_dispatcher_connect(
                self.hass, preview_signal(self._entry.entry_id), self._new_preview
            )
        )

    @callback
    def _new_preview(self) -> None:
        self._attr_image_last_updated = dt_util.utcnow()
        self.async_write_ha_state()

    @override
    async def async_image(self) -> bytes | None:
        """Return the picture."""
        return self._entry.runtime_data.preview
