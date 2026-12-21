"""Diagnostics: structure of the DKV answers, without tokens and ids."""

from __future__ import annotations

from typing import Any

from homeassistant.components.diagnostics import async_redact_data
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant

from .api import describe_shape

REDACT = {
    "refresh_token", "access_token", "username", "id", "activeSessionId",
    "chargePointId", "chargingStationId", "evseUid", "locationIdCa",
    "locationIdPlatform", "lpExtSstNr2", "stationIdGfx", "street", "zipCode",
    "latitude", "longitude", "cardHint", "cardShortHint", "contractId",
    "assignedTo", "customerUuid", "customerNumber", "email", "name",
    "imageUrl", "city",
}


async def async_get_config_entry_diagnostics(
    hass: HomeAssistant, entry: ConfigEntry
) -> dict[str, Any]:
    c = entry.runtime_data
    data = c.data or {}
    csv_text = data.get("sessions_csv") or ""
    lines = csv_text.splitlines()
    return {
        "entry": async_redact_data(dict(entry.data), REDACT),
        "options": dict(entry.options),
        "errors": data.get("errors"),
        "charge_points": async_redact_data(data.get("charge_points") or [], REDACT),
        "cards": async_redact_data(data.get("cards") or [], REDACT),
        "customer_shape": describe_shape(data.get("customer")),
        "hsre_overview_shape": describe_shape(data.get("hsre_overview")),
        "api_shapes": c.client.shapes,
        "sessions_csv_header": lines[0] if lines else None,
        "sessions_csv_rows": max(len(lines) - 1, 0),
        "sessions_columns": data.get("columns"),
        "sessions_parsed_last": [s.as_dict() for s in (data.get("sessions") or [])[-3:]],
        "totals": {k: v.as_dict() for k, v in (data.get("totals") or {}).items()},
    }
