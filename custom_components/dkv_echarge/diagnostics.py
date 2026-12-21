"""Diagnostics: structure of the DKV answers, without tokens and ids."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant


REDACT = {
    "refresh_token", "access_token", "cockpit_refresh_token", "username", "id", "activeSessionId",
    "chargePointId", "chargingStationId", "evseUid", "locationIdCa",
    "locationIdPlatform", "lpExtSstNr2", "stationIdGfx", "street", "zipCode",
    "latitude", "longitude", "cardHint", "cardShortHint", "contractId",
    "assignedTo", "customerUuid", "customerNumber", "email", "name",
    "imageUrl", "city", "cardNumber", "cardName", "PAN", "address", "evseId",
    "cdrId", "transactionId", "licensePlateAlias", "mileage",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    c = entry.runtime_data
    data = c.data or {}
    return {
        "entry": async_redact_data(dict(entry.data), REDACT),
        "options": dict(entry.options),
        "errors": data.get("errors"),
        "charge_points": async_redact_data(data.get("charge_points") or [], REDACT),
        "cards": async_redact_data(data.get("cards") or [], REDACT),
        "api_shapes": c.client.shapes,
        "transactions": {
            "count": len(data.get("transactions") or []),
            "contexts": data.get("tx_contexts"),
            "cards_found": len(c.card_numbers or []),
            "sample": async_redact_data((data.get("transactions") or [])[:3], REDACT),
        },
        "cockpit": None
        if not c.cockpit
        else {
            "expired": c.cockpit_expired,
            "claim_names": sorted(c.cockpit.claims.keys()),
            "userinfo_keys": c.cockpit.userinfo_keys,
            "customer_id_found": bool((c.cockpit._customer or {}).get("customerUuid")),  # noqa: SLF001
        },
        "tracker": {
            "since": c.tracker.data.get("since"),
            "counter": c.tracker.data.get("counter"),
            "lifetime": c.tracker.data.get("lifetime"),
            "month_start": c.tracker.data.get("month_start"),
            "active": c.tracker.data.get("active") is not None,
            "sessions": c.tracker.data.get("sessions", [])[-5:],
        },
    }
