"""Config flow for DKV eCharge (login like the DKV app)."""

from __future__ import annotations

import logging
import secrets
from datetime import datetime, timezone
from collections.abc import Mapping
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import callback
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import (
    DkvAuthError,
    DkvBlockedError,
    DkvClient,
    DkvError,
    DkvWrongUrl,
    build_authorize_url,
    generate_pkce,
    parse_login_input,
)
from .const import (
    COCKPIT_CLIENT_ID,
    COCKPIT_REDIRECT_URI,
    COCKPIT_SCOPE,
    CONF_COCKPIT_TOKEN,
    CONF_HISTORY_INTERVAL,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_HISTORY_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)
FIELD = "redirect_url"


class DkvConfigFlow(ConfigFlow, domain=DOMAIN):
    """Login: open link, log in, paste the com.dkv-mobility.app:// address."""

    VERSION = 1

    def __init__(self) -> None:
        self._verifier = ""
        self._url = ""

    def _new_link(self) -> None:
        self._verifier, challenge = generate_pkce()
        self._url = build_authorize_url(secrets.token_urlsafe(16), challenge)

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._login("user", user_input)

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._login("reauth_confirm", user_input)

    async def _login(self, step: str, user_input: dict[str, Any] | None) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        details = ""
        if user_input is not None:
            client = DkvClient(async_get_clientsession(self.hass), "")
            try:
                kind, value = parse_login_input(user_input[FIELD])
                if kind == "refresh_token":
                    client.refresh_token = value
                    await client.refresh()
                else:
                    await client.exchange_code(value, self._verifier)
            except DkvWrongUrl:
                errors["base"] = "wrong_url"
            except DkvAuthError as err:
                errors["base"] = "invalid_code"
                details = str(err)
            except DkvBlockedError:
                errors["base"] = "blocked"
            except DkvError as err:
                _LOGGER.warning("Login fehlgeschlagen: %s", err)
                errors["base"] = "cannot_connect"
                details = str(err)
            else:
                username = (
                    client.claims.get("preferred_username")
                    or client.claims.get("email")
                    or client.claims.get("sub")
                )
                data = {CONF_REFRESH_TOKEN: client.refresh_token, CONF_USERNAME: username}
                await self.async_set_unique_id(str(username).lower())
                if self.source == "reauth":
                    self._abort_if_unique_id_mismatch(reason="wrong_account")
                    return self.async_update_reload_and_abort(
                        self._get_reauth_entry(), data_updates=data
                    )
                self._abort_if_unique_id_configured()
                return self.async_create_entry(title=f"DKV {username}", data=data)
        # a code is only valid with the link it came from: new link each time
        self._new_link()
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema({vol.Required(FIELD): str}),
            description_placeholders={"login_url": self._url, "details": details},
            errors=errors,
        )

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return DkvOptionsFlow()


class DkvOptionsFlow(OptionsFlow):
    def __init__(self) -> None:
        self._verifier = ""
        self._url = ""

    async def async_step_init(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self.async_show_menu(step_id="init", menu_options=["settings", "cockpit"])

    async def async_step_settings(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        opts = self.config_entry.options
        if user_input is not None:
            return self.async_create_entry(data={**opts, **user_input})
        return self.async_show_form(
            step_id="settings",
            data_schema=vol.Schema(
                {
                    vol.Required(
                        CONF_SCAN_INTERVAL,
                        default=opts.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                    ): vol.All(int, vol.Range(min=MIN_SCAN_INTERVAL, max=3600)),
                    vol.Required(
                        CONF_HISTORY_INTERVAL,
                        default=opts.get(CONF_HISTORY_INTERVAL, DEFAULT_HISTORY_INTERVAL),
                    ): vol.All(int, vol.Range(min=5, max=1440)),
                }
            ),
        )

    async def async_step_cockpit(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        """Optional second login (web cockpit) for the charging history."""
        errors: dict[str, str] = {}
        details = ""
        if user_input is not None:
            client = DkvClient(
                async_get_clientsession(self.hass),
                "",
                client_id=COCKPIT_CLIENT_ID,
                redirect_uri=COCKPIT_REDIRECT_URI,
            )
            try:
                kind, value = parse_login_input(user_input[FIELD], COCKPIT_REDIRECT_URI)
                if kind == "refresh_token":
                    client.refresh_token = value
                    await client.refresh()
                else:
                    await client.exchange_code(value, self._verifier)
            except DkvWrongUrl:
                errors["base"] = "wrong_url_cockpit"
            except DkvAuthError as err:
                errors["base"] = "invalid_code"
                details = str(err)
            except DkvBlockedError:
                errors["base"] = "blocked"
            except DkvError as err:
                errors["base"] = "cannot_connect"
                details = str(err)
            else:
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    data={**self.config_entry.data, CONF_COCKPIT_TOKEN: client.refresh_token},
                )
                return self.async_create_entry(
                    data={
                        **self.config_entry.options,
                        "cockpit_login_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
        self._verifier, challenge = generate_pkce()
        self._url = build_authorize_url(
            secrets.token_urlsafe(16),
            challenge,
            client_id=COCKPIT_CLIENT_ID,
            redirect_uri=COCKPIT_REDIRECT_URI,
            scope=COCKPIT_SCOPE,
        )
        return self.async_show_form(
            step_id="cockpit",
            data_schema=vol.Schema({vol.Required(FIELD): str}),
            description_placeholders={"login_url": self._url, "details": details},
            errors=errors,
        )
