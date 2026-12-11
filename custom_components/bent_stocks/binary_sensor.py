"""Problem-Sensoren: melden, wenn Kurse nicht abgerufen werden können."""

from __future__ import annotations

from typing import Any

from homeassistant.components.binary_sensor import (
    BinarySensorDeviceClass,
    BinarySensorEntity,
)
from homeassistant.const import EntityCategory
from homeassistant.core import HomeAssistant
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import BentStocksConfigEntry
from .const import DOMAIN
from .coordinator import CryptoCoordinator, FundsCoordinator

PARALLEL_UPDATES = 0


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BentStocksConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Je Datenquelle einen Problem-Sensor anlegen."""
    data = entry.runtime_data
    entities: list[ProblemSensor] = []
    if data.crypto is not None:
        entities.append(ProblemSensor(data.crypto, entry.entry_id, "crypto"))
    if data.funds is not None:
        entities.append(ProblemSensor(data.funds, entry.entry_id, "funds"))
    async_add_entities(entities)


class ProblemSensor(
    CoordinatorEntity[CryptoCoordinator | FundsCoordinator], BinarySensorEntity
):
    """An, solange Kurse fehlen, veraltet sind oder der Abruf scheitert."""

    _attr_has_entity_name = True
    _attr_device_class = BinarySensorDeviceClass.PROBLEM
    _attr_entity_category = EntityCategory.DIAGNOSTIC

    def __init__(
        self,
        coordinator: CryptoCoordinator | FundsCoordinator,
        entry_id: str,
        kind: str,
    ) -> None:
        super().__init__(coordinator)
        self._attr_unique_id = f"{entry_id}_problem_{kind}"
        self._attr_translation_key = f"problem_{kind}"
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_status")},
            translation_key="status",
            manufacturer="bent.stocks",
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def available(self) -> bool:
        # Muss gerade dann verfügbar sein, wenn der Abruf scheitert.
        return True

    @property
    def is_on(self) -> bool:
        return bool(self.coordinator.problems)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        last = self.coordinator.last_success
        return {
            "problems": self.coordinator.problems,
            "last_success": last.isoformat() if last else None,
            "last_error": self.coordinator.last_error,
        }
