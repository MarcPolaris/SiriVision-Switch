"""Binary sensor platform for SiriVision Web-Smart switches."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SiriVisionCoordinator


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: SiriVisionCoordinator = hass.data[DOMAIN][entry.entry_id]
    async_add_entities(
        SiriVisionPortLinkSensor(coordinator, number)
        for number in coordinator.ports()
    )


class SiriVisionPortLinkSensor(CoordinatorEntity, BinarySensorEntity):
    """Link state of one switch port (on = cable/link up)."""

    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.CONNECTIVITY
    _attr_translation_key = "port_link"

    def __init__(self, coordinator: SiriVisionCoordinator, number: int) -> None:
        super().__init__(coordinator)
        self._number = number
        self._attr_unique_id = f"{coordinator.uid}_port{number}_link"
        self._attr_device_info = coordinator.ha_device_info
        self._attr_translation_placeholders = {"port": str(number)}

    @property
    def is_on(self) -> bool | None:
        data = self.coordinator.data
        port = data.ports.get(self._number) if data else None
        return port.link_up if port else None

    @property
    def icon(self) -> str:
        return "mdi:lan-connect" if self.is_on else "mdi:lan-disconnect"

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        port = data.ports.get(self._number) if data else None
        if port is None:
            return {}
        return {
            "port": port.number,
            "admin_enabled": port.admin_enabled,
            "speed_config": port.speed_config,
            "speed_actual": port.speed_actual,
            "speed_mbps": port.speed_mbps,
            "flow_control_config": port.flow_config,
            "flow_control_actual": port.flow_actual,
            "tx_packets": port.tx_packets,
            "rx_packets": port.rx_packets,
            "tx_errors": port.tx_errors,
            "rx_errors": port.rx_errors,
            "tx_pps": port.tx_pps,
            "rx_pps": port.rx_pps,
        }
