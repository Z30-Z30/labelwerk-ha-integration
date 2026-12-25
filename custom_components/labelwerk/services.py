"""Actions of the Labelwerk integration."""

import base64
import binascii
from collections.abc import Awaitable, Callable
from typing import Any

import probatio

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import ATTR_DEVICE_ID
from homeassistant.core import (
    HomeAssistant,
    ServiceCall,
    ServiceResponse,
    SupportsResponse,
    callback,
)
from homeassistant.exceptions import HomeAssistantError, ServiceValidationError
from homeassistant.helpers import config_validation as cv, device_registry as dr
from homeassistant.helpers.dispatcher import async_dispatcher_send

from .api import (
    LabelwerkApiError,
    LabelwerkAuthError,
    LabelwerkError,
    LabelwerkTimeoutError,
)
from .const import DOMAIN
from .coordinator import LabelwerkConfigEntry
from .entity import printer_identifier
from .image import preview_signal

SERVICE_PRINT = "print_label"
SERVICE_PREVIEW = "preview_label"

CONTENT = ("title", "text", "qr", "barcode", "image")

# Fields that have another name in the API
API_NAMES = {
    "barcode_type": "barcodeType",
    "length_mm": "lengthMm",
    "font_size_mm": "fontSizeMm",
    "code_size_mm": "codeSizeMm",
    "margin_mm": "marginMm",
}


def _number(minimum: float, maximum: float) -> probatio.All:
    return probatio.All(
        probatio.Coerce(float), probatio.Range(min=minimum, max=maximum)
    )


# The limits are those of the API
LABEL_FIELDS = {
    probatio.Optional(ATTR_DEVICE_ID): cv.string,
    **{probatio.Optional(key): cv.string for key in CONTENT},
    probatio.Optional("barcode_type"): probatio.In(
        ["code128", "ean13", "ean8", "upca", "code39", "interleaved2of5", "itf14"]
    ),
    probatio.Optional("dither"): cv.boolean,
    probatio.Optional("bold"): cv.boolean,
    probatio.Optional("align"): probatio.In(["left", "center", "right"]),
    probatio.Optional("direction"): probatio.In(["auto", "along", "across"]),
    probatio.Optional("length_mm"): _number(10, 1000),
    probatio.Optional("font_size_mm"): _number(1, 100),
    probatio.Optional("code_size_mm"): _number(5, 104),
    probatio.Optional("margin_mm"): _number(0, 20),
    probatio.Optional("roll"): cv.string,
    probatio.Optional("model"): cv.string,
}
PREVIEW_SCHEMA = probatio.Schema(LABEL_FIELDS)
PRINT_SCHEMA = probatio.Schema(
    {
        **LABEL_FIELDS,
        probatio.Optional("copies", default=1): probatio.All(
            probatio.Coerce(int), probatio.Range(min=1, max=50)
        ),
    }
)


@callback
def _target(call: ServiceCall) -> tuple[LabelwerkConfigEntry, str | None]:
    """Return the server to use and, if the call names one, the printer."""
    entries: list[LabelwerkConfigEntry] = [
        entry
        for entry in call.hass.config_entries.async_entries(DOMAIN)
        if entry.state is ConfigEntryState.LOADED
    ]
    if device_id := call.data.get(ATTR_DEVICE_ID):
        device = dr.async_get(call.hass).async_get(device_id)
        for entry in entries:
            if device is None or entry.entry_id != device.config_entry_id:
                continue
            prefix = printer_identifier(entry.entry_id, "")[1]
            for domain, identifier in device.identifiers:
                if domain == DOMAIN and identifier.startswith(prefix):
                    return entry, identifier.removeprefix(prefix)
            return entry, None
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="device_not_found"
        )
    if not entries:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="not_loaded"
        )
    if len(entries) > 1:
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="device_needed"
        )
    return entries[0], None


def _label(data: dict[str, Any], printer_id: str | None) -> dict[str, Any]:
    """Return the request for the API."""
    if not any(data.get(key, "").strip() for key in CONTENT):
        raise ServiceValidationError(
            translation_domain=DOMAIN, translation_key="empty_label"
        )
    label = {
        API_NAMES.get(key, key): value
        for key, value in data.items()
        if key != ATTR_DEVICE_ID
    }
    if printer_id is not None:
        label["printer"] = printer_id
    return label


async def _request(
    call: ServiceCall,
    entry: LabelwerkConfigEntry,
    send: Callable[[dict[str, Any]], Awaitable[dict[str, Any]]],
    label: dict[str, Any],
) -> dict[str, Any]:
    """Send a request and turn its errors into those of Home Assistant."""
    try:
        return await send(label)
    except LabelwerkAuthError as error:
        entry.async_start_reauth(call.hass)
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="auth_failed"
        ) from error
    except LabelwerkApiError as error:
        # 400: something in the call has to change. The rest is up to the printer.
        kind = ServiceValidationError if error.status == 400 else HomeAssistantError
        raise kind(
            translation_domain=DOMAIN,
            translation_key="refused",
            translation_placeholders={"error": str(error)},
        ) from error
    except LabelwerkTimeoutError as error:
        raise HomeAssistantError(
            translation_domain=DOMAIN, translation_key="timeout"
        ) from error
    except LabelwerkError as error:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="request_failed",
            translation_placeholders={"error": str(error)},
        ) from error


async def _print_label(call: ServiceCall) -> ServiceResponse:
    entry, printer_id = _target(call)
    label = _label(call.data, printer_id)
    coordinator = entry.runtime_data
    try:
        result = await _request(call, entry, coordinator.client.print, label)
    finally:
        # The roll may be used up now, or the cover open
        call.hass.async_create_task(coordinator.async_request_refresh())
    return result if call.return_response else None


async def _preview_label(call: ServiceCall) -> ServiceResponse:
    entry, printer_id = _target(call)
    label = _label(call.data, printer_id)
    coordinator = entry.runtime_data
    result = await _request(call, entry, coordinator.client.preview, label)
    try:
        coordinator.preview = base64.b64decode(result.pop("image"), validate=True)
    except (KeyError, TypeError, binascii.Error) as error:
        raise HomeAssistantError(
            translation_domain=DOMAIN,
            translation_key="request_failed",
            translation_placeholders={"error": "The answer holds no picture"},
        ) from error
    async_dispatcher_send(call.hass, preview_signal(entry.entry_id))
    return result if call.return_response else None


@callback
def async_setup_services(hass: HomeAssistant) -> None:
    """Register the actions."""
    hass.services.async_register(
        DOMAIN,
        SERVICE_PRINT,
        _print_label,
        PRINT_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
    hass.services.async_register(
        DOMAIN,
        SERVICE_PREVIEW,
        _preview_label,
        PREVIEW_SCHEMA,
        supports_response=SupportsResponse.OPTIONAL,
    )
