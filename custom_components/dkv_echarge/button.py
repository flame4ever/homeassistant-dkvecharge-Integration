"""Button to reload the charging history right away."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.config_entries import ConfigEntry
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback

from .coordinator import DkvCoordinator
from .entity import DkvEntity


async def async_setup_entry(
    hass: HomeAssistant, entry: ConfigEntry, async_add_entities: AddEntitiesCallback
) -> None:
    async_add_entities([DkvRefreshButton(entry.runtime_data)])


class DkvRefreshButton(DkvEntity, ButtonEntity):
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_icon = "mdi:refresh"

    def __init__(self, coordinator: DkvCoordinator) -> None:
        super().__init__(coordinator, "refresh")

    async def async_press(self) -> None:
        self.coordinator.force_history = True
        self.coordinator._slow_at = None  # noqa: SLF001
        await self.coordinator.async_request_refresh()
