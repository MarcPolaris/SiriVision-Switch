"""Sensor platform for SiriVision Web-Smart switches."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any, Callable

from homeassistant.components.sensor import (
    SensorEntity,
    SensorEntityDescription,
    SensorStateClass,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.entity_platform import AddEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from .const import DOMAIN
from .coordinator import SiriVisionCoordinator
from .parser import PortStatus, SwitchData

UNIT_PPS = "pps"
UNIT_MBPS = "Mbit/s"


@dataclass(frozen=True, kw_only=True)
class SiriVisionSensorDescription(SensorEntityDescription):
    """Describe a per-port sensor."""

    value_fn: Callable[[PortStatus], Any]
    extended: bool = False


PORT_SENSORS: tuple[SiriVisionSensorDescription, ...] = (
    SiriVisionSensorDescription(
        key="port_speed",
        translation_key="port_speed",
        native_unit_of_measurement=UNIT_MBPS,
        state_class=SensorStateClass.MEASUREMENT,
        icon="mdi:speedometer-medium",
        value_fn=lambda port: port.speed_mbps,
    ),
    SiriVisionSensorDescription(
        key="port_tx_packets",
        translation_key="port_tx_packets",
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:upload-network-outline",
        value_fn=lambda port: port.tx_packets,
    ),
    SiriVisionSensorDescription(
        key="port_rx_packets",
        translation_key="port_rx_packets",
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:download-network-outline",
        value_fn=lambda port: port.rx_packets,
    ),
    SiriVisionSensorDescription(
        key="port_tx_rate",
        translation_key="port_tx_rate",
        native_unit_of_measurement=UNIT_PPS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        icon="mdi:chart-line-variant",
        value_fn=lambda port: port.tx_pps,
    ),
    SiriVisionSensorDescription(
        key="port_rx_rate",
        translation_key="port_rx_rate",
        native_unit_of_measurement=UNIT_PPS,
        state_class=SensorStateClass.MEASUREMENT,
        suggested_display_precision=1,
        icon="mdi:chart-line",
        value_fn=lambda port: port.rx_pps,
    ),
    SiriVisionSensorDescription(
        key="port_tx_errors",
        translation_key="port_tx_errors",
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:alert-circle-outline",
        value_fn=lambda port: port.tx_errors,
        extended=True,
    ),
    SiriVisionSensorDescription(
        key="port_rx_errors",
        translation_key="port_rx_errors",
        state_class=SensorStateClass.TOTAL_INCREASING,
        icon="mdi:alert-circle-outline",
        value_fn=lambda port: port.rx_errors,
        extended=True,
    ),
)


async def async_setup_entry(
    hass: HomeAssistant, entry, async_add_entities: AddEntitiesCallback
) -> None:
    coordinator: SiriVisionCoordinator = hass.data[DOMAIN][entry.entry_id]
    entities: list[SensorEntity] = []

    for number in coordinator.ports():
        for description in PORT_SENSORS:
            if description.extended and not coordinator.extended:
                continue
            entities.append(SiriVisionPortSensor(coordinator, number, description))

    entities.extend(
        [
            SiriVisionAggregateSensor(
                coordinator,
                "connected_ports",
                "mdi:lan-connect",
                lambda data: sum(
                    1 for p in data.ports.values() if p.number in coordinator.ports() and p.link_up
                ),
            ),
            SiriVisionAggregateSensor(
                coordinator,
                "total_tx_packets",
                "mdi:upload-network-outline",
                lambda data: sum(
                    p.tx_packets for p in data.ports.values() if p.number in coordinator.ports()
                ),
                state_class=SensorStateClass.TOTAL_INCREASING,
            ),
            SiriVisionAggregateSensor(
                coordinator,
                "total_rx_packets",
                "mdi:download-network-outline",
                lambda data: sum(
                    p.rx_packets for p in data.ports.values() if p.number in coordinator.ports()
                ),
                state_class=SensorStateClass.TOTAL_INCREASING,
            ),
            SiriVisionConfigSensor(coordinator),
        ]
    )
    async_add_entities(entities)


class SiriVisionPortSensor(CoordinatorEntity, SensorEntity):
    """One metric of one switch port."""

    _attr_has_entity_name = True
    entity_description: SiriVisionSensorDescription

    def __init__(
        self,
        coordinator: SiriVisionCoordinator,
        number: int,
        description: SiriVisionSensorDescription,
    ) -> None:
        super().__init__(coordinator)
        self.entity_description = description
        self._number = number
        self._attr_unique_id = f"{coordinator.uid}_port{number}_{description.key}"
        self._attr_device_info = coordinator.ha_device_info
        self._attr_translation_key = description.translation_key
        self._attr_translation_placeholders = {"port": str(number)}

    @property
    def native_value(self):
        data = self.coordinator.data
        port = data.ports.get(self._number) if data else None
        if port is None:
            return None
        return self.entity_description.value_fn(port)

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
        }


class SiriVisionConfigSensor(CoordinatorEntity, SensorEntity):
    """Slow-changing configuration tables (VLAN, PVID, trunk, IGMP, MAC)."""

    _attr_has_entity_name = True
    _attr_translation_key = "config_overview"
    _attr_icon = "mdi:cog-outline"
    _attr_entity_category = EntityCategory.DIAGNOSTIC
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: SiriVisionCoordinator) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{coordinator.uid}_config_overview"
        self._attr_device_info = coordinator.ha_device_info

    @property
    def native_value(self):
        data = self.coordinator.data
        if not data:
            return None
        return sum(len(rows) for rows in data.config_snapshot.values())

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        if not data:
            return {}
        return {key: rows for key, rows in data.config_snapshot.items()}


class SiriVisionAggregateSensor(CoordinatorEntity, SensorEntity):
    """A switch-wide metric."""

    _attr_has_entity_name = True

    def __init__(
        self,
        coordinator: SiriVisionCoordinator,
        key: str,
        icon: str,
        value_fn: Callable[[SwitchData], Any],
        state_class: SensorStateClass | None = SensorStateClass.MEASUREMENT,
    ) -> None:
        super().__init__(coordinator)
        self._value_fn = value_fn
        self._attr_unique_id = f"{coordinator.uid}_{key}"
        self._attr_device_info = coordinator.ha_device_info
        self._attr_translation_key = key
        self._attr_icon = icon
        self._attr_state_class = state_class

    @property
    def native_value(self):
        if not self.coordinator.data:
            return None
        return self._value_fn(self.coordinator.data)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        data = self.coordinator.data
        if not data:
            return {}
        return {
            "model": data.device.model,
            "firmware": data.device.firmware,
            "ip_address": data.device.ip,
            "mac_address": data.device.mac,
            "ports_total": len(self.coordinator.ports()),
        }
