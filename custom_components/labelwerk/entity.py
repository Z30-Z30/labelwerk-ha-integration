"""Base entity for Labelwerk printers."""

from collections.abc import Callable, Iterable
from typing import Any, override

from homeassistant.core import callback
from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import LabelwerkConfigEntry, LabelwerkCoordinator


def printer_identifier(entry_id: str, printer_id: str) -> tuple[str, str]:
    """Return the device identifier of a printer."""
    return (DOMAIN, f"{entry_id}_{printer_id}")


class LabelwerkPrinterEntity(CoordinatorEntity[LabelwerkCoordinator]):
    """An entity of one printer."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: LabelwerkCoordinator, printer_id: str, key: str
    ) -> None:
        """Initialize the entity."""
        super().__init__(coordinator)
        self._printer_id = printer_id
        entry_id = coordinator.config_entry.entry_id
        printer = coordinator.data[printer_id]
        self._attr_unique_id = f"{entry_id}_{printer_id}_{key}"
        self._attr_device_info = DeviceInfo(
            identifiers={printer_identifier(entry_id, printer_id)},
            name=printer.get("name") or printer_id,
            manufacturer="Brother",
            model=(printer.get("model") or "").upper() or None,
            via_device_id=coordinator.server_device_id,
        )

    @property
    @override
    def available(self) -> bool:
        """A printer that is switched off is not in the list."""
        return super().available and self._printer_id in self.coordinator.data

    @property
    def printer(self) -> dict[str, Any]:
        """Return what the server last said about the printer."""
        return self.coordinator.data[self._printer_id]


@callback
def async_add_printers(
    entry: LabelwerkConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
    create: Callable[
        [LabelwerkCoordinator, str, dict[str, Any]], Iterable[LabelwerkPrinterEntity]
    ],
) -> None:
    """Add entities for the printers there are, and for those that appear later."""
    coordinator = entry.runtime_data
    known: set[str] = set()

    @callback
    def _add_new() -> None:
        new = coordinator.data.keys() - known
        known.update(new)
        if entities := [
            entity
            for printer_id in sorted(new)
            for entity in create(coordinator, printer_id, coordinator.data[printer_id])
        ]:
            async_add_entities(entities)

    _add_new()
    entry.async_on_unload(coordinator.async_add_listener(_add_new))
