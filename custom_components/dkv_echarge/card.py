"""The "DKV eCharge" card for any dashboard.

Serves the card's JavaScript, loads it in the frontend and answers the card's
question which cards to show (same blocks as the ready-made dashboard).
"""

from __future__ import annotations

from pathlib import Path
from typing import Any

import voluptuous as vol

from homeassistant.components import frontend, websocket_api
from homeassistant.components.http import StaticPathConfig
from homeassistant.config_entries import ConfigEntryState
from homeassistant.core import HomeAssistant, callback
from homeassistant.loader import async_get_integration

from .const import DOMAIN
from .dashboard import COLUMNS, blocks_for_entry

CARD_URL = f"/{DOMAIN}/dkv-echarge-card.js"
CARD_FILE = Path(__file__).parent / "frontend" / "dkv-echarge-card.js"


async def async_setup(hass: HomeAssistant) -> None:
    """Make the card available in all dashboards."""
    websocket_api.async_register_command(hass, ws_blocks)
    if "frontend" not in hass.config.components:
        return
    await hass.http.async_register_static_paths(
        [StaticPathConfig(CARD_URL, str(CARD_FILE), cache_headers=False)]
    )
    integration = await async_get_integration(hass, DOMAIN)
    frontend.add_extra_js_url(hass, f"{CARD_URL}?v={integration.version}")


@websocket_api.websocket_command({vol.Required("type"): f"{DOMAIN}/blocks"})
@callback
def ws_blocks(
    hass: HomeAssistant, connection: websocket_api.ActiveConnection, msg: dict[str, Any]
) -> None:
    """Return the card configs per block."""
    for entry in hass.config_entries.async_entries(DOMAIN):
        if entry.state is ConfigEntryState.LOADED:
            connection.send_result(
                msg["id"], {"blocks": blocks_for_entry(hass, entry), "columns": COLUMNS}
            )
            return
    connection.send_error(msg["id"], "not_loaded", "DKV eCharge ist noch nicht geladen")
