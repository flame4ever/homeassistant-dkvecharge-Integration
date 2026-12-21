"""Base entity for DKV eCharge."""

from __future__ import annotations

from homeassistant.helpers.device_registry import DeviceInfo
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import DkvCoordinator

DEVICE_WALLBOX = "wallbox"
DEVICE_CARD = "card"
DEVICE_ACCOUNT = "account"


class DkvEntity(CoordinatorEntity[DkvCoordinator]):
    """Common device info and unique id."""

    _attr_has_entity_name = True

    def __init__(
        self, coordinator: DkvCoordinator, key: str, device: str = DEVICE_WALLBOX
    ) -> None:
        super().__init__(coordinator)
        entry = coordinator.config_entry
        self._attr_unique_id = f"{entry.unique_id}_{key}"
        self._attr_translation_key = key
        if device == DEVICE_CARD:
            # public charging with the DKV card: own device, so the wallbox
            # page only shows what happens at home
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, f"{entry.unique_id}_card")},
                name="DKV Ladekarte",
                manufacturer="DKV Mobility",
                model="Ladekarte (öffentliches Laden)",
                configuration_url="https://my.dkv-mobility.com/",
            )
            return
        if device == DEVICE_ACCOUNT:
            self._attr_device_info = DeviceInfo(
                identifiers={(DOMAIN, f"{entry.unique_id}_account")},
                name="DKV Konto",
                manufacturer="DKV Mobility",
                model="Konto",
                configuration_url="https://my.dkv-mobility.com/",
            )
            return
        cp = coordinator.charge_point
        hw = cp.get("hardwareInfo") or {}
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, entry.unique_id)},
            # the charge point "name" from DKV is its technical id
            # (e.g. DE-GFX-…), which made every sensor name unreadable
            name="DKV Wallbox",
            serial_number=cp.get("name"),
            manufacturer=hw.get("chargePointVendor") or "DKV Mobility",
            model=hw.get("chargePointModel"),
            sw_version=hw.get("firmwareVersion"),
            configuration_url="https://my.dkv-mobility.com/emobility/refund/electricity/overview",
        )
