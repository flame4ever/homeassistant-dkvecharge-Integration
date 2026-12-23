"""DKV eCharge: wallbox status, reimbursement and charging history from DKV."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.typing import ConfigType
from homeassistant.helpers import config_validation as cv, issue_registry as ir
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from . import card, dashboard, login_view
from .api import DkvClient
from .const import (
    COCKPIT_CLIENT_ID,
    COCKPIT_REDIRECT_URI,
    CONF_COCKPIT_TOKEN,
    CONF_DASHBOARD,
    CONF_HISTORY_INTERVAL,
    CONF_REFRESH_TOKEN,
    CONF_SCAN_INTERVAL,
    DOMAIN,
)
from .coordinator import DkvCoordinator

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]

type DkvConfigEntry = ConfigEntry[DkvCoordinator]

CONFIG_SCHEMA = cv.config_entry_only_config_schema(DOMAIN)


async def async_setup(hass: HomeAssistant, config: ConfigType) -> bool:
    """Login return path and dashboard card (once per Home Assistant start)."""
    login_view.ensure_view(hass)
    await card.async_setup(hass)
    return True


async def async_setup_entry(hass: HomeAssistant, entry: DkvConfigEntry) -> bool:
    def _store_token(token: str) -> None:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_REFRESH_TOKEN: token}
        )

    client = DkvClient(
        async_get_clientsession(hass), entry.data[CONF_REFRESH_TOKEN], _store_token
    )
    cockpit = None
    if entry.data.get(CONF_COCKPIT_TOKEN):

        def _store_cockpit(token: str) -> None:
            hass.config_entries.async_update_entry(
                entry, data={**entry.data, CONF_COCKPIT_TOKEN: token}
            )

        cockpit = DkvClient(
            async_get_clientsession(hass),
            entry.data[CONF_COCKPIT_TOKEN],
            _store_cockpit,
            client_id=COCKPIT_CLIENT_ID,
            redirect_uri=COCKPIT_REDIRECT_URI,
        )
    ir.async_delete_issue(hass, DOMAIN, f"cockpit_expired_{entry.entry_id}")
    coordinator = DkvCoordinator(hass, entry, client, cockpit)
    coordinator.options_snapshot = _options(entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    if entry.options.get(CONF_DASHBOARD, True) and dashboard.async_register(hass, entry):
        entry.async_on_unload(lambda: dashboard.async_unregister(hass))
    return True


def _options(entry: ConfigEntry) -> tuple:
    return (
        entry.options.get(CONF_SCAN_INTERVAL),
        entry.options.get(CONF_HISTORY_INTERVAL),
        entry.options.get("cockpit_login_at"),
        entry.options.get("distance_km"),
        entry.options.get(CONF_DASHBOARD),
    )


async def _reload(hass: HomeAssistant, entry: DkvConfigEntry) -> None:
    """Reload on option changes only (token updates also call this)."""
    if entry.runtime_data.options_snapshot != _options(entry):
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: DkvConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
