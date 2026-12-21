"""Base entity for DKV eCharge."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DkvCoordinator


class DkvEntity(CoordinatorEntity[DkvCoordinator]):
    """Common device info and unique id."""

    _attr_has_entity_name = True

    def __init__(self, coordinator: DkvCoordinator, key: str) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_translation_key = key
        cp = coordinator.charge_point
        hw = cp.get("hardwareInfo") or {}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            name=cp.get("name") or "DKV Wallbox",
            manufacturer=hw.get("chargePointVendor") or "DKV Mobility",
            model=hw.get("chargePointModel"),
            sw_version=hw.get("firmwareVersion"),
            configuration_url="https://my.dkv-mobility.com/emobility/refund/electricity/overview",
        )
