"""Select platform: configured port speed/duplex."""

from __future__ import annotations

from typing import Any

from homeassistant.components.select import SelectEntity
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SiriVisionCoordinator
from .parser import lookup_option


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: SiriVisionCoordinator = hass.data[DOMAIN][entry.entry_id]
    if not coordinator.enable_controls:
        return
    async_add_entities(
        SiriVisionSpeedSelect(coordinator, number)
        for number in coordinator.ports()
        if number in coordinator.data.forms
        and coordinator.data.forms[number].speed_options
    )


class SiriVisionSpeedSelect(CoordinatorEntity, SelectEntity):
    """Configured speed/duplex for one port."""

    _attr_has_entity_name = True
    _attr_translation_key = "port_speed_config"
    _attr_icon = "mdi:speedometer"

    def __init__(self, coordinator: SiriVisionCoordinator, number: int) -> None:
        super().__init__(coordinator)
        self._number = number
        self._options: dict[str, str] = dict(coordinator.data.forms[number].speed_options)
        self._attr_unique_id = f"{coordinator.uid}_port{number}_speed_config"
        self._attr_device_info = coordinator.ha_device_info
        self._attr_translation_placeholders = {"port": str(number)}

    @property
    def options(self) -> list[str]:
        return list(self._options)

    @property
    def current_option(self) -> str | None:
        data = self.coordinator.data
        port = data.ports.get(self._number) if data else None
        if port is None:
            return None
        value = lookup_option(self._options, port.speed_config)
        return next((label for label, val in self._options.items() if val == value), None)

    async def async_select_option(self, option: str) -> None:
        value = self._options.get(option)
        if value is None:
            raise ValueError(f"Unknown speed option: {option}")
        await self.coordinator.async_write_port(self._number, speed_duplex=value)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        port = data.ports.get(self._number) if data else None
        if port is None:
            return {}
        return {
            "port": port.number,
            "speed_actual": port.speed_actual,
            "link_up": port.link_up,
            "note": "Changes are volatile until the Save configuration button is pressed",
        }
