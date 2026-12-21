"""Sensors for DKV eCharge."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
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
from .entity import DkvEntity


def _cp(c: DkvCoordinator) -> dict[str, Any]:
    return c.charge_point


def _reimb(c: DkvCoordinator) -> dict[str, Any]:
    return _cp(c).get("reimbursement") or {}


def _contract(c: DkvCoordinator) -> dict[str, Any]:
    contracts = _cp(c).get("currentMonthActiveContracts") or []
    if not contracts:
        return {}
    return sorted(contracts, key=lambda x: x.get("validFrom") or "")[-1]


def _currency(c: DkvCoordinator) -> str:
    return (
        _reimb(c).get("currencyIsoCode")
        or _contract(c).get("currency")
        or _last(c, "currency")
        or "EUR"
    )


def _total(c: DkvCoordinator, period: str, field: str) -> Any:
    totals = (c.data or {}).get("totals") or {}
    t = totals.get(period)
    if t is None:
        return None
    return round(getattr(t, field), 3 if field == "energy_kwh" else 2)


def _sessions(c: DkvCoordinator) -> list:
    return (c.data or {}).get("sessions") or []


def _last(c: DkvCoordinator, field: str) -> Any:
    sessions = _sessions(c)
    return getattr(sessions[-1], field) if sessions else None


def _ts(value: str | None):
    return dt_util.parse_datetime(value) if value else None


@dataclass(frozen=True, kw_only=True)
class DkvSensorDescription(SensorEntityDescription):
    value_fn: Callable[[DkvCoordinator], Any]
    unit_fn: Callable[[DkvCoordinator], str | None] | None = None
    attrs_fn: Callable[[DkvCoordinator], dict[str, Any]] | None = None
    needs_history: bool = False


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
        state_class=SensorStateClass.TOTAL,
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
        value_fn=lambda c: _contract(c).get("price"),
        unit_fn=lambda c: f"{_contract(c).get('currency') or _currency(c)}/kWh",
        attrs_fn=lambda c: {
            "valid_from": _contract(c).get("validFrom"),
            "approval_status": _contract(c).get("approvalStatus"),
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
    # --- charging history (web cockpit export) ---
    _count("sessions_month", lambda c: _total(c, "month", "count")),
    _energy("energy_month", lambda c: _total(c, "month", "energy_kwh"), history=True),
    _money("amount_month", lambda c: _total(c, "month", "amount"), history=True),
    _count("sessions_last_month", lambda c: _total(c, "last_month", "count")),
    _energy("energy_last_month", lambda c: _total(c, "last_month", "energy_kwh"), history=True),
    _money("amount_last_month", lambda c: _total(c, "last_month", "amount"), history=True),
    _count("sessions_year", lambda c: _total(c, "year", "count")),
    _energy("energy_year", lambda c: _total(c, "year", "energy_kwh"), history=True),
    _money("amount_year", lambda c: _total(c, "year", "amount"), history=True),
    DkvSensorDescription(
        key="last_session_start",
        device_class=SensorDeviceClass.TIMESTAMP,
        value_fn=lambda c: _last(c, "start"),
        attrs_fn=lambda c: {
            "end": (_last(c, "end").isoformat() if _last(c, "end") else None),
            "recent_sessions": [s.as_dict() for s in _sessions(c)[-10:]][::-1],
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
    # --- connection diagnostics ---
    DkvSensorDescription(
        key="connection",
        icon="mdi:cloud-check",
        entity_category=EntityCategory.DIAGNOSTIC,
        value_fn=lambda c: "ok" if not (c.data or {}).get("errors") else "teilweise",
        attrs_fn=lambda c: {
            "errors": (c.data or {}).get("errors"),
            "last_update": (c.data or {}).get("last_update"),
            "history_update": (c.data or {}).get("history_update"),
            "history_columns": (c.data or {}).get("columns"),
        },
    ),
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
        super().__init__(coordinator, description.key)
        self.entity_description = description

    @property
    def available(self) -> bool:
        if not super().available:
            return False
        if self.entity_description.needs_history:
            return "sessions_csv" in (self.coordinator.data or {}) and bool(
                (self.coordinator.data or {}).get("sessions_csv")
            )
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
