"""Config flow for SiriVision Web-Smart switches."""

from __future__ import annotations

import logging
import re
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import ConfigFlow, OptionsFlow
from homeassistant.const import CONF_HOST, CONF_PASSWORD, CONF_SCAN_INTERVAL, CONF_USERNAME
from homeassistant.core import callback
from homeassistant.helpers import selector
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import SiriVisionAuthError, SiriVisionClient, SiriVisionConnectionError
from .const import (
    CONF_ENABLE_CONTROLS,
    CONF_ENABLE_DANGEROUS,
    CONF_EXTENDED,
    CONF_PORTS,
    DATA_FIRMWARE,
    DATA_HARDWARE,
    DATA_MAC,
    DATA_MODEL,
    DEFAULT_ENABLE_CONTROLS,
    DEFAULT_ENABLE_DANGEROUS,
    DEFAULT_EXTENDED,
    DEFAULT_PORTS,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MAX_SCAN_INTERVAL,
    MIN_SCAN_INTERVAL,
    entry_setting,
)

_LOGGER = logging.getLogger(__name__)


def _base_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(CONF_HOST, default=defaults.get(CONF_HOST, "192.168.2.7")): str,
            vol.Required(CONF_USERNAME, default=defaults.get(CONF_USERNAME, "admin")): str,
            vol.Required(CONF_PASSWORD, default=defaults.get(CONF_PASSWORD, "admin")): selector.TextSelector(
                selector.TextSelectorConfig(type=selector.TextSelectorType.PASSWORD)
            ),
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)),
            vol.Optional(CONF_PORTS, default=defaults.get(CONF_PORTS, DEFAULT_PORTS)): str,
            vol.Optional(
                CONF_EXTENDED, default=defaults.get(CONF_EXTENDED, DEFAULT_EXTENDED)
            ): bool,
            vol.Optional(
                CONF_ENABLE_CONTROLS,
                default=defaults.get(CONF_ENABLE_CONTROLS, DEFAULT_ENABLE_CONTROLS),
            ): bool,
            vol.Optional(
                CONF_ENABLE_DANGEROUS,
                default=defaults.get(CONF_ENABLE_DANGEROUS, DEFAULT_ENABLE_DANGEROUS),
            ): bool,
        }
    )


def _options_schema(defaults: dict[str, Any]) -> vol.Schema:
    return vol.Schema(
        {
            vol.Required(
                CONF_SCAN_INTERVAL,
                default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            ): vol.All(vol.Coerce(int), vol.Range(min=MIN_SCAN_INTERVAL, max=MAX_SCAN_INTERVAL)),
            vol.Optional(CONF_PORTS, default=defaults.get(CONF_PORTS, DEFAULT_PORTS)): str,
            vol.Optional(
                CONF_EXTENDED, default=defaults.get(CONF_EXTENDED, DEFAULT_EXTENDED)
            ): bool,
            vol.Optional(
                CONF_ENABLE_CONTROLS,
                default=defaults.get(CONF_ENABLE_CONTROLS, DEFAULT_ENABLE_CONTROLS),
            ): bool,
            vol.Optional(
                CONF_ENABLE_DANGEROUS,
                default=defaults.get(CONF_ENABLE_DANGEROUS, DEFAULT_ENABLE_DANGEROUS),
            ): bool,
        }
    )


class SiriVisionConfigFlow(ConfigFlow, domain=DOMAIN):
    """Handle a config flow for a switch."""

    VERSION = 1

    async def async_step_user(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        if user_input is not None:
            host = user_input[CONF_HOST].strip()
            client = SiriVisionClient(
                async_get_clientsession(self.hass),
                host,
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
            )
            try:
                info = await client.async_get_info()
            except SiriVisionAuthError:
                errors["base"] = "invalid_auth"
            except SiriVisionConnectionError:
                errors["base"] = "cannot_connect"
            except Exception:  # noqa: BLE001 - never leak an unhandled flow error
                _LOGGER.exception("Unexpected error while validating switch")
                errors["base"] = "unknown"
            else:
                unique_id = re.sub(r"[^0-9a-f]", "", info.mac.lower()) or re.sub(
                    r"\W", "_", host.lower()
                )
                await self.async_set_unique_id(unique_id)
                self._abort_if_unique_id_configured(updates={CONF_HOST: host})

                data = {
                    CONF_HOST: host,
                    CONF_USERNAME: user_input[CONF_USERNAME],
                    CONF_PASSWORD: user_input[CONF_PASSWORD],
                    CONF_SCAN_INTERVAL: user_input[CONF_SCAN_INTERVAL],
                    CONF_PORTS: user_input.get(CONF_PORTS, DEFAULT_PORTS),
                    CONF_EXTENDED: user_input.get(CONF_EXTENDED, DEFAULT_EXTENDED),
                    CONF_ENABLE_CONTROLS: user_input.get(
                        CONF_ENABLE_CONTROLS, DEFAULT_ENABLE_CONTROLS
                    ),
                    CONF_ENABLE_DANGEROUS: user_input.get(
                        CONF_ENABLE_DANGEROUS, DEFAULT_ENABLE_DANGEROUS
                    ),
                    DATA_MODEL: info.model,
                    DATA_MAC: info.mac,
                    DATA_FIRMWARE: info.firmware,
                    DATA_HARDWARE: info.hardware,
                }
                title = info.model or "SiriVision Web-Smart Switch"
                return self.async_create_entry(title=f"{title} ({host})", data=data)

        return self.async_show_form(
            step_id="user", data_schema=_base_schema(user_input or {}), errors=errors
        )

    async def async_step_reauth(self, entry_data):
        """Start reauthentication after the switch rejected our credentials."""
        entry_id = self.context.get("entry_id")
        self._reauth_entry = (
            self.hass.config_entries.async_get_entry(entry_id) if entry_id else None
        )
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(self, user_input: dict[str, Any] | None = None):
        errors: dict[str, str] = {}
        entry = getattr(self, "_reauth_entry", None)
        if entry is None:
            return self.async_abort(reason="reauth_failed")

        if user_input is not None:
            client = SiriVisionClient(
                async_get_clientsession(self.hass),
                entry.data[CONF_HOST],
                user_input[CONF_USERNAME],
                user_input[CONF_PASSWORD],
            )
            try:
                await client.async_get_info()
            except SiriVisionAuthError:
                errors["base"] = "invalid_auth"
            except SiriVisionConnectionError:
                errors["base"] = "cannot_connect"
            else:
                self.hass.config_entries.async_update_entry(
                    entry,
                    data={
                        **dict(entry.data),
                        CONF_USERNAME: user_input[CONF_USERNAME],
                        CONF_PASSWORD: user_input[CONF_PASSWORD],
                    },
                )
                await self.hass.config_entries.async_reload(entry.entry_id)
                return self.async_abort(reason="reauth_successful")

        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_USERNAME, default=entry.data.get(CONF_USERNAME, "admin")
                    ): str,
                    vol.Required(CONF_PASSWORD): selector.TextSelector(
                        selector.TextSelectorConfig(
                            type=selector.TextSelectorType.PASSWORD
                        )
                    ),
                }
            ),
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry):
        return SiriVisionOptionsFlow()


class SiriVisionOptionsFlow(OptionsFlow):
    """Adjust polling interval, port selection and entity detail level.

    Uses ``self.config_entry`` supplied by Home Assistant (2024.11+).
    """

    async def async_step_init(self, user_input: dict[str, Any] | None = None):
        if user_input is not None:
            return self.async_create_entry(title="", data=user_input)

        entry = self.config_entry
        defaults = {
            CONF_SCAN_INTERVAL: entry_setting(entry, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
            CONF_PORTS: entry_setting(entry, CONF_PORTS, DEFAULT_PORTS),
            CONF_EXTENDED: entry_setting(entry, CONF_EXTENDED, DEFAULT_EXTENDED),
            CONF_ENABLE_CONTROLS: entry_setting(
                entry, CONF_ENABLE_CONTROLS, DEFAULT_ENABLE_CONTROLS
            ),
            CONF_ENABLE_DANGEROUS: entry_setting(
                entry, CONF_ENABLE_DANGEROUS, DEFAULT_ENABLE_DANGEROUS
            ),
        }
        return self.async_show_form(
            step_id="init", data_schema=_options_schema(defaults)
        )
