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
    CRYPTO_PERIODS,
    CryptoCoin,
    CryptoCoordinator,
    Fund,
    FundsCoordinator,
    Quote,
    trend,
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

# Zeiträume, für die bei Krypto eigene Veränderungs-Sensoren entstehen
# (1h steht nur als Attribut am Kurs-Sensor, ist als Sensor zu unruhig).
CRYPTO_CHANGE_SENSORS: tuple[str, ...] = ("24h", "7d", "30d")

TREND_ICONS = {
    "up": "mdi:trending-up",
    "down": "mdi:trending-down",
    "flat": "mdi:trending-neutral",
}


async def async_setup_entry(
    hass: HomeAssistant,
    entry: BentStocksConfigEntry,
    async_add_entities: AddConfigEntryEntitiesCallback,
) -> None:
    """Sensoren anlegen und bei neuen Daten automatisch ergänzen."""
    data = entry.runtime_data

    if (crypto := data.crypto) is not None:
        known_crypto: set[tuple[str, str]] = set()

        @callback
        def _add_new_coins() -> None:
            if crypto.data is None:
                return
            new: list[SensorEntity] = []
            for symbol, coin in crypto.data.items():
                if (symbol, "price") not in known_crypto:
                    known_crypto.add((symbol, "price"))
                    new.append(CryptoSensor(crypto, entry.entry_id, coin))
                for period in CRYPTO_CHANGE_SENSORS:
                    if period in coin.percent_change and (
                        (symbol, period) not in known_crypto
                    ):
                        known_crypto.add((symbol, period))
                        new.append(
                            CryptoChangeSensor(crypto, entry.entry_id, coin, period)
                        )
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


def _crypto_device(entry_id: str) -> DeviceInfo:
    return DeviceInfo(
        identifiers={(DOMAIN, f"{entry_id}_crypto")},
        translation_key="crypto",
        manufacturer=MANUFACTURER,
        entry_type=DeviceEntryType.SERVICE,
    )


class _CryptoBase(CoordinatorEntity[CryptoCoordinator], SensorEntity):
    """Gemeinsame Basis der Krypto-Sensoren."""

    _attr_has_entity_name = True
    _attr_attribution = ATTRIBUTION
    _attr_state_class = SensorStateClass.MEASUREMENT

    def __init__(self, coordinator: CryptoCoordinator, coin: CryptoCoin) -> None:
        super().__init__(coordinator)
        self.symbol = coin.symbol

    @property
    def _coin(self) -> CryptoCoin | None:
        if self.coordinator.data is None:
            return None
        return self.coordinator.data.get(self.symbol)


class CryptoSensor(_CryptoBase):
    """Kurs einer Kryptowährung."""

    def __init__(
        self, coordinator: CryptoCoordinator, entry_id: str, coin: CryptoCoin
    ) -> None:
        super().__init__(coordinator, coin)
        self._attr_unique_id = f"{entry_id}_crypto_{coin.symbol}"
        self._attr_name = coin.name
        self._attr_native_unit_of_measurement = coin.currency or DEFAULT_CURRENCY
        self._attr_suggested_display_precision = _precision(coin.price)
        self._attr_device_info = _crypto_device(entry_id)

    @property
    def available(self) -> bool:
        coin = self._coin
        return (
            self.coordinator.within_stale_limit
            and coin is not None
            and coin.price is not None
        )

    @property
    def native_value(self) -> float | None:
        coin = self._coin
        return coin.price if coin else None

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        coin = self._coin
        if coin is None:
            return {"symbol": self.symbol}
        attrs: dict[str, Any] = {
            "symbol": coin.symbol,
            "last_updated": coin.price_updated,
            "stale": coin.stale,
        }
        for period, value in coin.percent_change.items():
            attrs[f"percent_change_{period}"] = value
        if "24h" in coin.percent_change:
            attrs["trend"] = trend(coin.percent_change["24h"])
        if coin.market_cap is not None:
            attrs["market_cap"] = coin.market_cap
        if coin.volume_24h is not None:
            attrs["volume_24h"] = coin.volume_24h
        return attrs


class CryptoChangeSensor(_CryptoBase):
    """Prozentuale Veränderung einer Kryptowährung über einen Zeitraum."""

    _attr_native_unit_of_measurement = PERCENTAGE
    _attr_suggested_display_precision = 2

    def __init__(
        self,
        coordinator: CryptoCoordinator,
        entry_id: str,
        coin: CryptoCoin,
        period: str,
    ) -> None:
        super().__init__(coordinator, coin)
        self.period = period
        self._attr_unique_id = f"{entry_id}_crypto_{coin.symbol}_change_{period}"
        self._attr_translation_key = f"crypto_change_{period}"
        self._attr_translation_placeholders = {"coin": coin.name}
        self._attr_device_info = _crypto_device(entry_id)

    @property
    def native_value(self) -> float | None:
        coin = self._coin
        return coin.percent_change.get(self.period) if coin else None

    @property
    def available(self) -> bool:
        return self.coordinator.within_stale_limit and self.native_value is not None

    @property
    def icon(self) -> str | None:
        return TREND_ICONS.get(trend(self.native_value) or "", None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        coin = self._coin
        return {
            "symbol": self.symbol,
            "trend": trend(self.native_value),
            "stale": bool(coin and coin.stale),
        }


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
        return (
            self.coordinator.within_stale_limit
            and quote is not None
            and self._getter(quote) is not None
        )

    @property
    def native_value(self) -> float | None:
        quote = self._quote
        return self._getter(quote) if quote else None

    @property
    def _trend(self) -> str | None:
        quote = self._quote
        if quote is None:
            return None
        return trend(
            quote.percent_change
            if quote.percent_change is not None
            else quote.price_change
        )

    @property
    def icon(self) -> str | None:
        # Kurs-Sensoren behalten das Standard-Icon, Veränderungen zeigen die Richtung.
        if self.value_key == "price":
            return None
        return TREND_ICONS.get(self._trend or "", None)

    @property
    def extra_state_attributes(self) -> dict[str, Any]:
        fund = self._fund
        quote = self._quote
        if fund is None or quote is None:
            return {}
        attrs: dict[str, Any] = {
            "isin": fund.isin,
            "wkn": fund.wkn,
            "boerse": quote.exchange,
            "time": self.coordinator.data.time,
            "trend": self._trend,
            "updated": quote.updated,
            "stale": quote.stale,
        }
        if self.value_key == "price":
            attrs["price_change"] = quote.price_change
            attrs["percent_change"] = quote.percent_change
        return attrs
