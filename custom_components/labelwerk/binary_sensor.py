"""Binary sensors for Labelwerk."""

from typing import Any, override

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback

from .coordinator import LabelwerkConfigEntry
from .entity import LabelwerkPrinterEntity, async_add_printers

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: LabelwerkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Set up the binary sensors."""
    async_add_printers(
        entry,
        async_add_entities,
        lambda coordinator, printer_id, _: [
            LabelwerkProblemSensor(coordinator, printer_id, "problem")
        ],
    )


class LabelwerkProblemSensor(LabelwerkPrinterEntity, BinarySensorEntity):
    """On when the printer cannot print: cover open, no roll, …"""

    _attr_device_class = BinarySensorDeviceClass.PROBLEM

    @property
    @override
    def is_on(self) -> bool:
        """A network printer only reports when it does not answer at all."""
        return self.printer.get("ready") is False

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any]:
        """Return what is wrong, in the words of the server."""
        return {"problems": self.printer.get("problems") or []}
