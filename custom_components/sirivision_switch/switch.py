"""Switch platform: enable/disable a physical switch port."""

from __future__ import annotations

from typing import Any

from homeassistant.components.switch import SwitchEntity
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SiriVisionCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: SiriVisionCoordinator = hass.data[DOMAIN][entry.entry_id]
    # The pause switch is local-only and must exist even when device control
    # entities are disabled or the switch itself is unreachable.
    entities: list[SwitchEntity] = [SiriVisionPollingSwitch(coordinator)]
    if coordinator.enable_controls:
        entities.extend(
            SiriVisionPortSwitch(coordinator, number)
            for number in coordinator.ports()
            if number in coordinator.data.forms
        )
    async_add_entities(entities)


class SiriVisionPortSwitch(CoordinatorEntity, SwitchEntity):
    """Administrative state of one port (on = port enabled)."""

    _attr_has_entity_name = True
    _attr_translation_key = "port_admin"
    _attr_icon = "mdi:ethernet"

    def __init__(self, coordinator: SiriVisionCoordinator, number: int) -> None:
        super().__init__(coordinator)
        self._number = number
        self._attr_unique_id = f"{coordinator.uid}_port{number}_admin"
        self._attr_device_info = coordinator.ha_device_info
        self._attr_translation_placeholders = {"port": str(number)}

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        port = data.ports.get(self._number) if data else None
        return port.admin_enabled if port else None

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self.coordinator.async_write_port(self._number, state=True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self.coordinator.async_write_port(self._number, state=False)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        port = data.ports.get(self._number) if data else None
        if port is None:
            return {}
        return {
            "port": port.number,
            "link_up": port.link_up,
            "speed_config": port.speed_config,
            "speed_actual": port.speed_actual,
            "flow_config": port.flow_config,
            "note": "Changes are volatile until the Save configuration button is pressed",
        }


class SiriVisionPollingSwitch(CoordinatorEntity, SwitchEntity):
    """Local-only switch that suspends all background HTTP polling.

    The switch's embedded web server only copes with one management session;
    leaving a polling loop running kicks a browser session offline. While
    paused, entities keep their last known values and no GET is issued -
    including the 5-minute configuration snapshot.
    """

    _attr_has_entity_name = True
    _attr_translation_key = "pause_polling"

    def __init__(self, coordinator: SiriVisionCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.uid}_pause_polling"
        self._attr_device_info = coordinator.ha_device_info

    @property
    def available(self) -> bool:
        # Must stay controllable even when the switch is offline or paused.
        return True

    @property
    def _paused(self) -> bool:
        # A config-entry reload can mix a freshly imported platform with an
        # older coordinator still cached in sys.modules. Stay defensive.
        return bool(getattr(self.coordinator, "paused", False))

    @property
    def icon(self) -> str:
        return "mdi:pause-circle" if self._paused else "mdi:play-circle-outline"

    @property
    def is_on(self) -> bool:
        return self._paused

    async def _set_paused(self, paused: bool) -> None:
        setter = getattr(self.coordinator, "async_set_paused", None)
        if setter is None:
            raise HomeAssistantError(
                "SiriVision code is outdated; restart Home Assistant core "
                "to load version 2.1 before using the pause switch"
            )
        await setter(paused)

    async def async_turn_on(self, **kwargs: Any) -> None:
        await self._set_paused(True)

    async def async_turn_off(self, **kwargs: Any) -> None:
        await self._set_paused(False)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        coordinator = self.coordinator
        return {
            "polling": "paused" if self._paused else "active",
            "poll_count": getattr(coordinator, "poll_count", 0),
            "last_poll": getattr(coordinator, "last_poll", None),
            "note": (
                "Turn on before opening the switch web UI; explicit control "
                "actions (port switch, save, clear stats) are not blocked"
            ),
        }
