"""Binary sensors for DKV eCharge."""

from __future__ import annotations

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import DkvCoordinator
from .entity import DkvEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: DkvCoordinator = entry.runtime_data
    async_add_entities([DkvChargingSensor(coordinator)])


class DkvChargingSensor(DkvEntity, BinarySensorEntity):
    """On while DKV reports an active charging session."""

    _attr_device_class = BinarySensorDeviceClass.BATTERY_CHARGING

    def __init__(self, coordinator: DkvCoordinator) -> None:
        super().__init__(coordinator, "charging")

    @property
    def is_on(self) -> bool:
        return self.coordinator.charge_point.get("activeSessionId") is not None
