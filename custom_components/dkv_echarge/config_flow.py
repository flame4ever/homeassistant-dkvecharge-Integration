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
from homeassistant.helpers.network import NoURLAvailableError, get_url

from . import login_view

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
    CONF_DASHBOARD,
    CONF_DISTANCE_KM,
    CONF_HISTORY_INTERVAL,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    CONF_USERNAME,
    DEFAULT_DISTANCE_KM,
    DEFAULT_HISTORY_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    HELPER_GUIDE_URL,
    HELPER_URL,
    MIN_SCAN_INTERVAL,
)

_LOGGER = logging.getLogger(__name__)
FIELD = "redirect_url"


def _cockpit_link() -> tuple[str, str]:
    """(verifier, url) for the cockpit login. Without prompt=login, so a
    browser that is still logged in at DKV goes straight through."""
    verifier, challenge = generate_pkce()
    url = build_authorize_url(
        secrets.token_urlsafe(16),
        challenge,
        client_id=COCKPIT_CLIENT_ID,
        redirect_uri=COCKPIT_REDIRECT_URI,
        scope=COCKPIT_SCOPE,
        prompt=None,
    )
    return verifier, url


async def _cockpit_exchange(hass, raw: str, verifier: str) -> str:
    """Return the cockpit refresh token; raises DkvError subclasses."""
    client = DkvClient(
        async_get_clientsession(hass),
        "",
        client_id=COCKPIT_CLIENT_ID,
        redirect_uri=COCKPIT_REDIRECT_URI,
    )
    kind, value = parse_login_input(raw, COCKPIT_REDIRECT_URI)
    if kind == "refresh_token":
        client.refresh_token = value
        await client.refresh()
    else:
        await client.exchange_code(value, verifier)
    return client.refresh_token


def _cockpit_error(err: Exception) -> tuple[str, str]:
    if isinstance(err, DkvWrongUrl):
        return "wrong_url_cockpit", ""
    if isinstance(err, DkvAuthError):
        return "invalid_code", str(err)
    if isinstance(err, DkvBlockedError):
        return "blocked", ""
    return "cannot_connect", str(err)


class DkvConfigFlow(ConfigFlow, domain=DOMAIN):
    """Login: open link, log in, paste the com.dkv-mobility.app:// address."""

    VERSION = 1

    def __init__(self) -> None:
        self._verifier = ""
        self._url = ""
        self._data: dict[str, Any] = {}
        self._error = ""
        self._client: DkvClient | None = None

    def _new_link(self) -> None:
        self._verifier, challenge = generate_pkce()
        self._url = build_authorize_url(secrets.token_urlsafe(16), challenge)

    def _login_menu(self, step_id: str) -> ConfigFlowResult:
        return self.async_show_menu(
            step_id=step_id,
            menu_options=["auto", "manual"],
            description_placeholders={"helper_url": HELPER_URL, "guide_url": HELPER_GUIDE_URL},
        )

    async def async_step_user(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return self._login_menu("user")

    async def async_step_reauth(self, entry_data: Mapping[str, Any]) -> ConfigFlowResult:
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return self._login_menu("reauth_confirm")

    async def async_step_manual(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        return await self._login("manual", user_input)

    # -- login like the app (browser returns to Home Assistant) ----------

    async def async_step_auto(self, user_input: dict[str, Any] | None = None) -> ConfigFlowResult:
        if user_input is None:
            try:
                base = get_url(self.hass, prefer_external=False, allow_ip=True)
            except NoURLAvailableError:
                return await self.async_step_manual()
            self._verifier, challenge = generate_pkce()
            state = login_view.make_state(base)
            login_view.register(self.hass, state, self.flow_id)
            url = build_authorize_url(state, challenge, prompt=None)
            return self.async_external_step(step_id="auto", url=url)
        login_view.forget(self.hass, self.flow_id)
        client = DkvClient(async_get_clientsession(self.hass), "")
        try:
            await client.exchange_code(user_input["code"], self._verifier)
        except DkvError as err:
            _LOGGER.warning("Login fehlgeschlagen: %s", err)
            self._error = str(err)
            return self.async_external_step_done(next_step_id="auto_failed")
        self._client = client
        return self.async_external_step_done(next_step_id="auto_done")

    async def async_step_auto_failed(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        if user_input is not None:
            return await self.async_step_auto()
        return self.async_show_form(
            step_id="auto_failed",
            data_schema=vol.Schema({}),
            description_placeholders={"details": self._error},
        )

    async def async_step_auto_done(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        return await self._finish(self._client)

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
                return await self._finish(client)
        # a code is only valid with the link it came from: new link each time
        self._new_link()
        return self.async_show_form(
            step_id=step,
            data_schema=vol.Schema({vol.Required(FIELD): str}),
            description_placeholders={"login_url": self._url, "details": details},
            errors=errors,
        )

    async def _finish(self, client: DkvClient) -> ConfigFlowResult:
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
        self._data = data
        return self._create()

    def _create(self) -> ConfigFlowResult:
        return self.async_create_entry(
            title=f"DKV {self._data[CONF_USERNAME]}", data=self._data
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
                    vol.Required(
                        CONF_DISTANCE_KM,
                        default=opts.get(CONF_DISTANCE_KM, DEFAULT_DISTANCE_KM),
                    ): vol.All(vol.Coerce(float), vol.Range(min=1, max=1000)),
                    vol.Required(
                        CONF_DASHBOARD, default=opts.get(CONF_DASHBOARD, True)
                    ): bool,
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
            try:
                token = await _cockpit_exchange(self.hass, user_input[FIELD], self._verifier)
            except DkvError as err:
                errors["base"], details = _cockpit_error(err)
            else:
                self.hass.config_entries.async_update_entry(
                    self.config_entry,
                    data={**self.config_entry.data, CONF_COCKPIT_TOKEN: token},
                )
                return self.async_create_entry(
                    data={
                        **self.config_entry.options,
                        "cockpit_login_at": datetime.now(timezone.utc).isoformat(),
                    }
                )
        self._verifier, url = _cockpit_link()
        return self.async_show_form(
            step_id="cockpit",
            data_schema=vol.Schema({vol.Required(FIELD): str}),
            description_placeholders={"login_url": url, "details": details},
            errors=errors,
        )
