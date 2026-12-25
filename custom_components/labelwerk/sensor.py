"""Sensors for Labelwerk."""

from typing import Any, override

from homeassistant.components.sensor import SensorEntity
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
    """Set up the sensors."""
    async_add_printers(
        entry,
        async_add_entities,
        # A network printer cannot be asked which roll it holds
        lambda coordinator, printer_id, printer: (
            [LabelwerkRollSensor(coordinator, printer_id, "roll")]
            if printer.get("connection") != "network"
            else []
        ),
    )


class LabelwerkRollSensor(LabelwerkPrinterEntity, SensorEntity):
    """The roll in the printer."""

    _attr_translation_key = "roll"

    @property
    @override
    def native_value(self) -> str | None:
        """Return the name of the roll."""
        return (self.printer.get("roll") or {}).get("name")

    @property
    @override
    def extra_state_attributes(self) -> dict[str, Any] | None:
        """Return the size of the roll; continuous rolls have no length."""
        if not (roll := self.printer.get("roll")):
            return None
        return {
            "roll_id": roll.get("id"),
            "kind": roll.get("kind"),
            "width_mm": roll.get("widthMm"),
            "length_mm": roll.get("lengthMm"),
        }
