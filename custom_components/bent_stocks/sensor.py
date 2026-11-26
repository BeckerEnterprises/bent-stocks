"""Sensoren für Stocks (bent.stocks)."""

from __future__ import annotations

from collections.abc import Callable
from typing import Any

from homeassistant.components.sensor import SensorEntity, SensorStateClass
from homeassistant.const import PERCENTAGE
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers.device_registry import DeviceEntryType, DeviceInfo
from homeassistant.helpers.entity_platform import AddConfigEntryEntitiesCallback
from homeassistant.helpers.update_coordinator import CoordinatorEntity

from . import BentStocksConfigEntry
from .const import ATTRIBUTION, DOMAIN
from .coordinator import (
    CryptoCoin,
    CryptoCoordinator,
    Fund,
    FundsCoordinator,
    Quote,
)

PARALLEL_UPDATES = 0

DEFAULT_CURRENCY = "EUR"
MANUFACTURER = "bent.stocks"

# Kennzahlen je Börse: key -> (Einheit, Nachkommastellen, Wert aus Quote)
# Kurse kommen teils mit 3 Nachkommastellen -> ungerundet anzeigen (None).
FUND_VALUES: dict[str, tuple[str, int | None, Callable[[Quote], float | None]]] = {
    "price": (DEFAULT_CURRENCY, None, lambda q: q.price),
    "change": (DEFAULT_CURRENCY, None, lambda q: q.price_change),
    "percent": (PERCENTAGE, 2, lambda q: q.percent_change),
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BentStocksConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren anlegen und bei neuen Daten automatisch ergänzen."""
    data = entry.runtime_data

    if (crypto := data.crypto) is not None:
        known_coins: set[str] = set()

        @callback
        def _add_new_coins() -> None:
            if crypto.data is None:
                return
            new = [
                CryptoSensor(crypto, entry.entry_id, coin)
                for symbol, coin in crypto.data.items()
                if symbol not in known_coins
            ]
            known_coins.update(entity.symbol for entity in new)
            if new:
                async_add_entities(new)

        _add_new_coins()
        entry.async_on_unload(crypto.async_add_listener(_add_new_coins))

    if (funds := data.funds) is not None:
        known_quotes: set[tuple[str, str]] = set()

        @callback
        def _add_new_quotes() -> None:
            if funds.data is None:
                return
            new: list[FundSensor] = []
            for fund in funds.data.funds.values():
                for quote in fund.quotes.values():
                    ident = (fund.key, quote.exchange_id)
                    if ident in known_quotes:
                        continue
                    known_quotes.add(ident)
                    new.extend(
                        FundSensor(funds, entry.entry_id, fund, quote, value_key)
                        for value_key in FUND_VALUES
                    )
            if new:
                async_add_entities(new)

        _add_new_quotes()
        entry.async_on_unload(funds.async_add_listener(_add_new_quotes))


def _precision(value: float | None) -> int:
    """Sinnvolle Anzeige-Genauigkeit je nach Größenordnung."""
    if value is None:
        return 2
    value = abs(value)
    if value >= 1:
        return 2
    if value >= 0.01:
        return 4
    return 6


class CryptoSensor(CoordinatorEntity[CryptoCoordinator], SensorEntity):
    """Kurs einer Kryptowährung."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self, coordinator: CryptoCoordinator, entry_id: str, coin: CryptoCoin
    ) -> None:
        super().__init__(coordinator)
        self.symbol = coin.symbol
        self._attr_unique_id = f"{entry_id}_crypto_{coin.symbol}"
        self._attr_name = coin.name
        self._attr_native_unit_of_measurement = coin.currency or DEFAULT_CURRENCY
        self._attr_suggested_display_precision = _precision(coin.price)
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_crypto")},
            translation_key="crypto",
            manufacturer=MANUFACTURER,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _coin(self) -> CryptoCoin | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get(self.symbol)

    @property
    def available(self) -> bool:
        coin = self._coin
        return super().available and coin is not None and coin.price is not None

    @property
    def native_value(self) -> float | None:
        coin = self._coin
        return coin.price if coin else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        coin = self._coin
        if coin is None:
            return {"symbol": self.symbol}
        return {"symbol": coin.symbol, "last_updated": coin.price_updated}


class FundSensor(CoordinatorEntity[FundsCoordinator], SensorEntity):
    """Kurs, Veränderung oder prozentuale Veränderung eines Wertpapiers an einer Börse."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(
        self,
        coordinator: FundsCoordinator,
        entry_id: str,
        fund: Fund,
        quote: Quote,
        value_key: str,
    ) -> None:
        super().__init__(coordinator)
        self.fund_key = fund.key
        self.exchange_id = quote.exchange_id
        self.value_key = value_key
        unit, precision, self._getter = FUND_VALUES[value_key]
        self._attr_unique_id = (
            f"{entry_id}_funds_{fund.key}_{quote.exchange_id}_{value_key}"
        )
        self._attr_translation_key = value_key
        self._attr_translation_placeholders = {"exchange": quote.exchange}
        self._attr_native_unit_of_measurement = unit
        self._attr_suggested_display_precision = precision
        self._attr_device_info = DeviceInfo(
            identifiers={(DOMAIN, f"{entry_id}_fund_{fund.key}")},
            name=fund.name,
            manufacturer=MANUFACTURER,
            model=f"ISIN {fund.isin}" if fund.isin else None,
            serial_number=f"WKN {fund.wkn}" if fund.wkn else None,
            entry_type=DeviceEntryType.SERVICE,
        )

    @property
    def _fund(self) -> Fund | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.funds.get(self.fund_key)

    @property
    def _quote(self) -> Quote | None:
        fund = self._fund
        return fund.quotes.get(self.exchange_id) if fund else None

    @property
    def available(self) -> bool:
        quote = self._quote
        return super().available and quote is not None and self._getter(quote) is not None

    @property
    def native_value(self) -> float | None:
        quote = self._quote
        return self._getter(quote) if quote else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        fund = self._fund
        quote = self._quote
        if fund is None or quote is None:
            return {}
        return {
            "isin": fund.isin,
            "wkn": fund.wkn,
            "boerse": quote.exchange,
            "time": self.coordinator.data.time,
        }
