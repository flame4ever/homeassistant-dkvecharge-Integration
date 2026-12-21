"""Sensors for DKV eCharge."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Any

from homeassistant.components.sensor import (
    SensorDeviceClass,
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory, UnitOfEnergy, UnitOfTime
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.util import dt as dt_util

from .coordinator import DkvCoordinator
from .entity import DEVICE_ACCOUNT, DEVICE_CARD, DEVICE_WALLBOX, DkvEntity


def _cp(c: DkvCoordinator) -> dict[str, Any]:
    return c.charge_point


def _reimb(c: DkvCoordinator) -> dict[str, Any]:
    return _cp(c).get("reimbursement") or {}


def _contract(c: DkvCoordinator) -> dict[str, Any]:
    contracts = _cp(c).get("currentMonthActiveContracts") or []
    if not contracts:
        return {}
    return sorted(contracts, key=lambda x: x.get("validFrom") or "")[-1]


def _contract_price_eur(c: DkvCoordinator) -> float | None:
    """DKV gives the price in the sub currency (ct) when subCurrency is set."""
    contract = _contract(c)
    price = contract.get("price")
    if price is None:
        return None
    if contract.get("subCurrency") or price > 5:
        return round(price / 100, 5)
    return price


def _currency(c: DkvCoordinator) -> str:
    return (
        _reimb(c).get("currencyIsoCode")
        or _contract(c).get("currency")
        or _last(c, "currency")
        or "EUR"
    )


_CSV_FIELD = {"energy": "energy_kwh", "amount": "amount"}


def _home_dkv_sessions(c: DkvCoordinator):
    """Home charging sessions as DKV lists them (cockpit export or app)."""
    data = c.data or {}
    return data.get("csv_sessions") or data.get("tx_home") or None


def _csv_totals(c: DkvCoordinator, period: str):
    data = c.data or {}
    totals = data.get("csv_totals") or data.get("tx_home_totals") or {}
    return totals.get(period)


def _public_totals(c: DkvCoordinator, period: str, source: str = "tx_public"):
    return ((c.data or {}).get(f"{source}_totals") or {}).get(period)


def _public(c: DkvCoordinator, period: str, key: str, source: str = "tx_public"):
    totals = _public_totals(c, period, source)
    if totals is None:
        return None
    if key == "count":
        return totals.count
    value = getattr(totals, _CSV_FIELD[key])
    return round(value, 3 if key == "energy" else 2)


def _last_public(c: DkvCoordinator, source: str = "tx_public"):
    sessions = (c.data or {}).get(source) or []
    return sessions[-1] if sessions else None


def _public_last_attrs(c: DkvCoordinator, source: str = "tx_public") -> dict[str, Any]:
    last = _last_public(c, source)
    sessions = (c.data or {}).get(source) or []
    attrs = last.as_dict() if last else {}
    attrs["recent_sessions"] = [s.as_dict() for s in sessions[-10:]][::-1]
    return attrs


def _period(c: DkvCoordinator, period: str, key: str) -> float | None:
    """From the DKV history (cockpit login) if present, else recorded in HA."""
    totals = _csv_totals(c, period)
    if totals is not None:
        value = getattr(totals, _CSV_FIELD[key])
    else:
        value = c.tracker.period(period, key)
    return None if value is None else round(value, 3 if key == "energy" else 2)


def _count_sessions(c: DkvCoordinator, period: str) -> int:
    totals = _csv_totals(c, period)
    return totals.count if totals is not None else c.tracker.count(period)


def _last_session(c: DkvCoordinator) -> dict[str, Any] | None:
    csv_sessions = _home_dkv_sessions(c)
    if csv_sessions:
        return csv_sessions[-1].as_dict()
    return c.tracker.last_session


def _recent(c: DkvCoordinator) -> list[dict[str, Any]]:
    csv_sessions = _home_dkv_sessions(c)
    if csv_sessions:
        return [s.as_dict() for s in csv_sessions[-10:]][::-1]
    return c.tracker.recent


def _last(c: DkvCoordinator, field: str) -> Any:
    last = _last_session(c)
    if not last:
        return None
    if field in ("start", "end"):
        return dt_util.parse_datetime(last.get(field) or "")
    if field == "duration_min" and last.get("running"):
        start = dt_util.parse_datetime(last["start"])
        return round((dt_util.utcnow() - start).total_seconds() / 60, 1) if start else None
    return last.get(field)


def _sum_12(c: DkvCoordinator, key: str) -> float | None:
    rows = (c.data or {}).get(key)
    if not rows:
        return None
    return round(sum(r["amount"] for r in rows), 2)


def _home_12(c: DkvCoordinator) -> int | None:
    rows = (c.data or {}).get("tx_home_monthly")
    return sum(r["count"] for r in rows) if rows else None


def _dist(c: DkvCoordinator, kind: str) -> int | None:
    summary = (c.data or {}).get("tx_distance")
    return summary[kind] if summary else None


def _dist_attrs(c: DkvCoordinator, kind: str) -> dict[str, Any]:
    summary = (c.data or {}).get("tx_distance") or {}
    return {
        "share_percent": (summary.get("share") or {}).get(kind),
        "total_sessions": summary.get("total"),
        "limit_km": c.distance_km,
        "home_position": c.home_source,
        "unknown_distance": summary.get("unknown"),
        "monthly": {m: v[kind] for m, v in (summary.get("monthly") or {}).items()},
        "sessions": [x for x in summary.get("sessions") or [] if x["kind"] == kind][:30],
    }


def _ts(value: str | None):
    return dt_util.parse_datetime(value) if value else None


@dataclass(frozen=True, kw_only=True)
class DkvSensorDescription(SensorEntityDescription):
    value_fn: Callable[[DkvCoordinator], Any]
    unit_fn: Callable[[DkvCoordinator], str | None] | None = None
    attrs_fn: Callable[[DkvCoordinator], dict[str, Any]] | None = None
    needs_history: bool = False
    device: str = DEVICE_WALLBOX


def _money(key: str, fn, state_class=SensorStateClass.TOTAL, history=False, icon="mdi:cash"):
    return DkvSensorDescription(
        key=key,
        device_class=SensorDeviceClass.MONETARY,
        state_class=state_class,
        suggested_display_precision=2,
        value_fn=fn,
        unit_fn=_currency,
        needs_history=history,
        icon=icon,
    )


def _energy(key: str, fn, state_class=SensorStateClass.TOTAL, history=False):
    return DkvSensorDescription(
        key=key,
        device_class=SensorDeviceClass.ENERGY,
        state_class=state_class,
        native_unit_of_measurement=UnitOfEnergy.KILO_WATT_HOUR,
        suggested_display_precision=2,
        value_fn=fn,
        needs_history=history,
    )


def _count(key: str, fn):
    return DkvSensorDescription(
        key=key,
        icon="mdi:counter",
        value_fn=fn,
        needs_history=True,
    )


SENSORS: tuple[DkvSensorDescription, ...] = (
    # --- live from the wallbox (DKV app backend) ---
    DkvSensorDescription(
        key="status",
        icon="mdi:ev-station",
        value_fn=lambda c: _cp(c).get("status"),
        attrs_fn=lambda c: {
            "active_session_id": _cp(c).get("activeSessionId"),
            "remote_start_stop": _cp(c).get("remoteStartStopCapable"),
            "plugs": _cp(c).get("plugs"),
            "current_type": _cp(c).get("currentType"),
        },
    ),
    DkvSensorDescription(
        key="status_received",
        device_class=SensorDeviceClass.TIMESTAMP,
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: _ts(_cp(c).get("statusReceived")),
    ),
    _energy(
        "reimbursement_energy",
        lambda c: _reimb(c).get("consumption"),
        state_class=SensorStateClass.TOTAL_INCREASING,
    ),
    _money("reimbursement_amount", lambda c: _reimb(c).get("sum")),
    DkvSensorDescription(
        key="contract_price",
        icon="mdi:currency-eur",
        suggested_display_precision=4,
        value_fn=lambda c: _contract_price_eur(c),
        unit_fn=lambda c: f"{_contract(c).get('currency') or _currency(c)}/kWh",
        attrs_fn=lambda c: {
            "valid_from": _contract(c).get("validFrom"),
            "approval_status": _contract(c).get("approvalStatus"),
            "price_sub_currency": _contract(c).get("price"),
            "sub_currency": _contract(c).get("subCurrency"),
            "new_contract": _cp(c).get("newContract"),
        },
    ),
    DkvSensorDescription(
        key="contract_status",
        icon="mdi:file-sign",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: _contract(c).get("approvalStatus"),
    ),
    DkvSensorDescription(
        key="max_power",
        icon="mdi:flash",
        native_unit_of_measurement="kW",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: _max_power(c),
    ),
    DkvSensorDescription(
        key="firmware",
        icon="mdi:chip",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: (_cp(c).get("hardwareInfo") or {}).get("firmwareVersion"),
    ),
    DkvSensorDescription(
        key="charge_card",
        icon="mdi:card-account-details",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: _card(c).get("cardShortHint") or _card(c).get("cardHint"),
        attrs_fn=lambda c: {
            k: _card(c).get(k)
            for k in ("type", "chargeCardIssuer", "verificationStatus", "compatible")
        },
    ),
    # --- charging history (recorded by Home Assistant) ---
    _count("sessions_month", lambda c: _count_sessions(c, "month")),
    _energy("energy_month", lambda c: _period(c, "month", "energy"), state_class=None, history=True),
    _money("amount_month", lambda c: _period(c, "month", "amount"), state_class=None, history=True),
    _count("sessions_last_month", lambda c: _count_sessions(c, "last_month")),
    _energy("energy_last_month", lambda c: _period(c, "last_month", "energy"), state_class=None, history=True),
    _money("amount_last_month", lambda c: _period(c, "last_month", "amount"), state_class=None, history=True),
    _count("sessions_year", lambda c: _count_sessions(c, "year")),
    _energy("energy_year", lambda c: _period(c, "year", "energy"), state_class=None, history=True),
    _money("amount_year", lambda c: _period(c, "year", "amount"), state_class=None, history=True),
    DkvSensorDescription(
        key="last_session_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: _last(c, "start"),
        attrs_fn=lambda c: {
            "end": _last(c, "end"),
            "running": bool((_last_session(c) or {}).get("running")),
            "source": "dkv" if _home_dkv_sessions(c) else "home_assistant",
            "recent_sessions": _recent(c),
            "recorded_since": c.tracker.data.get("since"),
        },
        needs_history=True,
    ),
    _energy("last_session_energy", lambda c: _last(c, "energy_kwh"), state_class=None, history=True),
    _money("last_session_amount", lambda c: _last(c, "amount"), state_class=None, history=True),
    DkvSensorDescription(
        key="last_session_duration",
        device_class=SensorDeviceClass.DURATION,
        native_unit_of_measurement=UnitOfTime.MINUTES,
        suggested_display_precision=0,
        value_fn=lambda c: _last(c, "duration_min"),
        needs_history=True,
    ),
    # --- public charging with the DKV card (app: "Alle Transaktionen") ---
    _count("public_sessions_month", lambda c: _public(c, "month", "count")),
    _energy("public_energy_month", lambda c: _public(c, "month", "energy"), state_class=None),
    _money("public_amount_month", lambda c: _public(c, "month", "amount"), state_class=None),
    _count("public_sessions_last_month", lambda c: _public(c, "last_month", "count")),
    _energy("public_energy_last_month", lambda c: _public(c, "last_month", "energy"), state_class=None),
    _money("public_amount_last_month", lambda c: _public(c, "last_month", "amount"), state_class=None),
    _count("public_sessions_year", lambda c: _public(c, "year", "count")),
    _energy("public_energy_year", lambda c: _public(c, "year", "energy"), state_class=None),
    _money("public_amount_year", lambda c: _public(c, "year", "amount"), state_class=None),
    DkvSensorDescription(
        key="last_public_charge",
        icon="mdi:ev-station",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: (_last_public(c).start if _last_public(c) else None),
        attrs_fn=_public_last_attrs,
    ),
    # --- home charging with the DKV card, as DKV lists it ---
    _count("card_home_sessions_month", lambda c: _public(c, "month", "count", "tx_home")),
    _energy("card_home_energy_month", lambda c: _public(c, "month", "energy", "tx_home"), state_class=None),
    _money("card_home_amount_month", lambda c: _public(c, "month", "amount", "tx_home"), state_class=None),
    _count("card_home_sessions_last_month", lambda c: _public(c, "last_month", "count", "tx_home")),
    _energy("card_home_energy_last_month", lambda c: _public(c, "last_month", "energy", "tx_home"), state_class=None),
    _money("card_home_amount_last_month", lambda c: _public(c, "last_month", "amount", "tx_home"), state_class=None),
    _count("card_home_sessions_year", lambda c: _public(c, "year", "count", "tx_home")),
    _energy("card_home_energy_year", lambda c: _public(c, "year", "energy", "tx_home"), state_class=None),
    _money("card_home_amount_year", lambda c: _public(c, "year", "amount", "tx_home"), state_class=None),
    DkvSensorDescription(
        key="last_card_home_charge",
        icon="mdi:home-lightning-bolt",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: (
            _last_public(c, "tx_home").start if _last_public(c, "tx_home") else None
        ),
        attrs_fn=lambda c: _public_last_attrs(c, "tx_home"),
    ),
    # --- last 12 months ---
    DkvSensorDescription(
        key="amount_12_months",
        icon="mdi:chart-bar",
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        value_fn=lambda c: _sum_12(c, "tx_home_monthly"),
        unit_fn=_currency,
        attrs_fn=lambda c: {"monthly": (c.data or {}).get("tx_home_monthly") or []},
    ),
    DkvSensorDescription(
        key="public_amount_12_months",
        icon="mdi:chart-bar",
        device_class=SensorDeviceClass.MONETARY,
        suggested_display_precision=2,
        value_fn=lambda c: _sum_12(c, "tx_public_monthly"),
        unit_fn=_currency,
        attrs_fn=lambda c: {"monthly": (c.data or {}).get("tx_public_monthly") or []},
    ),
    DkvSensorDescription(
        key="home_sessions_12_months",
        icon="mdi:home-lightning-bolt",
        value_fn=lambda c: _home_12(c),
        attrs_fn=lambda c: {
            "share_percent": (((c.data or {}).get("tx_distance") or {}).get("share") or {}).get("home"),
            "total_sessions": ((c.data or {}).get("tx_distance") or {}).get("total"),
            "monthly": {
                r["month"]: r["count"] for r in (c.data or {}).get("tx_home_monthly") or []
            },
        },
    ),
    DkvSensorDescription(
        key="public_far_12_months",
        icon="mdi:map-marker-distance",
        value_fn=lambda c: _dist(c, "far"),
        attrs_fn=lambda c: _dist_attrs(c, "far"),
    ),
    DkvSensorDescription(
        key="public_near_12_months",
        icon="mdi:map-marker-radius",
        value_fn=lambda c: _dist(c, "near"),
        attrs_fn=lambda c: _dist_attrs(c, "near"),
    ),
    # --- connection diagnostics ---
    DkvSensorDescription(
        key="connection",
        icon="mdi:cloud-check",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: "ok" if not (c.data or {}).get("errors") else "teilweise",
        attrs_fn=lambda c: {
            "errors": (c.data or {}).get("errors"),
            "last_update": (c.data or {}).get("last_update"),
            "cockpit_login": (
                "keine Berechtigung"
                if c.cockpit_no_access
                else "abgelaufen"
                if c.cockpit_expired
                else ("aktiv" if c.cockpit else "nicht eingerichtet")
            ),
            "history_columns": (c.data or {}).get("csv_columns"),
            "transaction_contexts": (c.data or {}).get("tx_contexts"),
            "transactions": len((c.data or {}).get("transactions") or []),
        },
    ),
)


_CARD_KEYS = {
    "charge_card", "last_public_charge", "last_card_home_charge",
    "public_amount_12_months", "public_far_12_months", "public_near_12_months",
    "home_sessions_12_months",
    *(
        f"{prefix}_{w}_{p}"
        for prefix in ("public", "card_home")
        for w in ("sessions", "energy", "amount")
        for p in ("month", "last_month", "year")
    ),
}
SENSORS = tuple(
    replace(d, device=DEVICE_CARD)
    if d.key in _CARD_KEYS
    else replace(d, device=DEVICE_ACCOUNT)
    if d.key == "connection"
    else d
    for d in SENSORS
)


def _max_power(c: DkvCoordinator) -> float | None:
    connectors = (_cp(c).get("hardwareInfo") or {}).get("connectors") or []
    values = [x.get("maxElectricPower") for x in connectors if x.get("maxElectricPower")]
    if not values:
        return None
    watts = max(values)
    return round(watts / 1000, 1) if watts > 1000 else watts


def _card(c: DkvCoordinator) -> dict[str, Any]:
    cards = (c.data or {}).get("cards") or []
    for card in cards:
        if card.get("default"):
            return card
    return cards[0] if cards else {}


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: DkvCoordinator = entry.runtime_data
    async_add_entities(DkvSensor(coordinator, d) for d in SENSORS)


class DkvSensor(DkvEntity, SensorEntity):
    entity_description: DkvSensorDescription

    def __init__(self, coordinator: DkvCoordinator, description: DkvSensorDescription) -> None:
        super().__init__(coordinator, description.key, description.device)
        self.entity_description = description
        self._attr_translation_placeholders = {"km": f"{coordinator.distance_km:g}"}

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        return True

    @property
    def native_value(self) -> Any:
        return self.entity_description.value_fn(self.coordinator)

    @property
    def native_unit_of_measurement(self) -> str | None:
        if self.entity_description.unit_fn:
            return self.entity_description.unit_fn(self.coordinator)
        return self.entity_description.native_unit_of_measurement

    @property
    def extra_state_attributes(self) -> dict[str, Any] | None:
        if self.entity_description.attrs_fn:
            return self.entity_description.attrs_fn(self.coordinator)
        return None
