"""Config flow for Labelwerk."""

from collections.abc import Mapping
from typing import Any, override

import probatio

from homeassistant.config_entries import ConfigFlow, ConfigFlowResult
from homeassistant.const import CONF_API_TOKEN, CONF_URL, CONF_VERIFY_SSL
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    LabelwerkAuthError,
    LabelwerkClient,
    LabelwerkConnectionError,
    LabelwerkError,
    LabelwerkUnsupportedError,
    normalize_url,
)
from .const import DOMAIN, LOGGER

EXAMPLE_URL = "http://192.168.1.20:8080"
PASSWORD = TextSelector(TextSelectorConfig(type=TextSelectorType.PASSWORD))

SERVER_SCHEMA = probatio.Schema(
    {
        probatio.Required(CONF_URL): TextSelector(),
        probatio.Optional(CONF_API_TOKEN): PASSWORD,
        probatio.Required(CONF_VERIFY_SSL, default=True): bool,
    }
)
REAUTH_SCHEMA = probatio.Schema({probatio.Required(CONF_API_TOKEN): PASSWORD})


class LabelwerkConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle the config flow of Labelwerk."""

    VERSION = 1

    async def _check(self, data: dict[str, Any]) -> dict[str, str]:
        """Return the errors met when connecting; tidies the address in `data`."""
        try:
            data[CONF_URL] = normalize_url(data[CONF_URL])
        except ValueError:
            return {CONF_URL: "invalid_url"}
        client = LabelwerkClient(
            async_get_clientsession(self.hass, verify_ssl=data[CONF_VERIFY_SSL]),
            data[CONF_URL],
            data.get(CONF_API_TOKEN),
        )
        try:
            await client.about()
        except LabelwerkAuthError:
            return {CONF_API_TOKEN: "invalid_auth"}
        except LabelwerkConnectionError:
            return {"base": "cannot_connect"}
        except LabelwerkUnsupportedError:
            return {"base": "unsupported"}
        except LabelwerkError as error:
            LOGGER.warning("Labelwerk refused the connection: %s", error)
            return {"base": "unknown"}
        return {}

    @override
    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the address of the server."""
        errors: dict[str, str] = {}
        if user_input is not None and not (errors := await self._check(user_input)):
            self._async_abort_entries_match({CONF_URL: user_input[CONF_URL]})
            return self.async_create_entry(title="Labelwerk", data=user_input)
        return self.async_show_form(
            step_id="user",
            data_schema=self.add_suggested_values_to_schema(SERVER_SCHEMA, user_input),
            errors=errors,
            description_placeholders={"example_url": EXAMPLE_URL},
        )

    async def async_step_reconfigure(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Change the address or the token."""
        entry = self._get_reconfigure_entry()
        errors: dict[str, str] = {}
        if user_input is not None and not (errors := await self._check(user_input)):
            if user_input[CONF_URL] != entry.data[CONF_URL]:
                self._async_abort_entries_match({CONF_URL: user_input[CONF_URL]})
            # `data`, not `data_updates`: an emptied token has to go
            return self.async_update_reload_and_abort(entry, data=user_input)
        return self.async_show_form(
            step_id="reconfigure",
            data_schema=self.add_suggested_values_to_schema(
                SERVER_SCHEMA, user_input or entry.data
            ),
            errors=errors,
            description_placeholders={"example_url": EXAMPLE_URL},
        )

    async def async_step_reauth(
        self, entry_data: Mapping[str, Any]
    ) -> ConfigFlowResult:
        """The server wants a token, or another one."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Ask for the token."""
        entry = self._get_reauth_entry()
        errors: dict[str, str] = {}
        if user_input is not None:
            errors = await self._check({**entry.data, **user_input})
            if not errors:
                return self.async_update_reload_and_abort(
                    entry, data_updates=user_input
                )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=REAUTH_SCHEMA,
            errors=errors,
            description_placeholders={"url": entry.data[CONF_URL]},
        )
