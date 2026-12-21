"""DKV eCharge: wallbox status, reimbursement and charging history from DKV."""

from __future__ import annotations

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import DkvClient
from .const import CONF_HISTORY_INTERVAL, CONF_REFRESH_TOKEN, CONF_SCAN_INTERVAL
from .coordinator import DkvCoordinator

PLATFORMS = [Platform.SENSOR, Platform.BINARY_SENSOR, Platform.BUTTON]

type DkvConfigEntry = ConfigEntry[DkvCoordinator]


async def async_setup_entry(hass: HomeAssistant, entry: DkvConfigEntry) -> bool:
    def _store_token(token: str) -> None:
        hass.config_entries.async_update_entry(
            entry, data={**entry.data, CONF_REFRESH_TOKEN: token}
        )

    client = DkvClient(
        async_get_clientsession(hass), entry.data[CONF_REFRESH_TOKEN], _store_token
    )
    coordinator = DkvCoordinator(hass, entry, client)
    coordinator.options_snapshot = _options(entry)
    await coordinator.async_config_entry_first_refresh()
    entry.runtime_data = coordinator
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_reload))
    return True


def _options(entry: ConfigEntry) -> tuple:
    return (entry.options.get(CONF_SCAN_INTERVAL), entry.options.get(CONF_HISTORY_INTERVAL))


async def _reload(hass: HomeAssistant, entry: DkvConfigEntry) -> None:
    """Reload on option changes only (token updates also call this)."""
    if entry.runtime_data.options_snapshot != _options(entry):
        await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: DkvConfigEntry) -> bool:
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
