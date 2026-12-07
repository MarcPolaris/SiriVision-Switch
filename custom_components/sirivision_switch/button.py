"""Button platform: switch-level actions."""

from __future__ import annotations

from homeassistant.components.button import ButtonEntity
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SiriVisionCoordinator

ACTIONS = (
    ("save_config", "async_save_config", "mdi:content-save-check", False),
    ("clear_stats", "async_clear_stats", "mdi:counter", False),
    ("reboot", "async_reboot", "mdi:restart", True),
)


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: SiriVisionCoordinator = hass.data[DOMAIN][entry.entry_id]
    if not coordinator.enable_controls:
        return
    async_add_entities(
        SiriVisionActionButton(coordinator, key, action, icon)
        for key, action, icon, dangerous in ACTIONS
        if not dangerous or coordinator.enable_dangerous
    )


class SiriVisionActionButton(CoordinatorEntity, ButtonEntity):
    """An action on the switch itself."""

    _attr_has_entity_name = True
    _attr_entity_category = EntityCategory.CONFIG

    def __init__(
        self,
        coordinator: SiriVisionCoordinator,
        key: str,
        action: str,
        icon: str,
    ) -> None:
        super().__init__(coordinator)
        self._action = action
        self._attr_unique_id = f"{coordinator.uid}_{key}"
        self._attr_device_info = coordinator.ha_device_info
        self._attr_translation_key = key
        self._attr_icon = icon

    async def async_press(self) -> None:
        await getattr(self.coordinator, self._action)()
