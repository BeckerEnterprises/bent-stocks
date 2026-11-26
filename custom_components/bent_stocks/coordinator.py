"""Datenabruf und Aufbereitung der JSON-Dateien."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field
from datetime import timedelta
import logging
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed

from .const import CRYPTO_FILE, DOMAIN, FUNDS_FILE, REQUEST_TIMEOUT

_LOGGER = logging.getLogger(__name__)


CRYPTO_PERIODS: tuple[str, ...] = ("1h", "24h", "7d", "30d")


def trend(value: float | None) -> str | None:
    """Richtung einer Veränderung: up, down oder flat."""
    if value is None:
        return None
    if value > 0:
        return "up"
    if value < 0:
        return "down"
    return "flat"


class CannotConnect(Exception):
    """Server nicht erreichbar oder HTTP-Fehler."""


class InvalidData(Exception):
    """Antwort ist kein erwartetes JSON."""


@dataclass(slots=True)
class CryptoCoin:
    """Ein Coin aus crypto.json."""

    symbol: str
    name: str
    price: float | None
    currency: str | None
    price_updated: str | None
    last_updated: str | None
    # Veränderung in Prozent je Zeitraum ("1h", "24h", "7d", "30d"); nur
    # Zeiträume, die der Server liefert, sind enthalten.
    percent_change: dict[str, float | None] = field(default_factory=dict)
    market_cap: float | None = None
    volume_24h: float | None = None


@dataclass(slots=True)
class Quote:
    """Kurs eines Wertpapiers an einer Börse."""

    exchange_id: str
    exchange: str
    price: float | None
    price_change: float | None
    percent_change: float | None


@dataclass(slots=True)
class Fund:
    """Ein Wertpapier aus funds.json."""

    key: str
    name: str
    isin: str | None
    wkn: str | None
    quotes: dict[str, Quote] = field(default_factory=dict)


@dataclass(slots=True)
class FundsData:
    """Aufbereiteter Inhalt von funds.json."""

    funds: dict[str, Fund]
    time: str | None


def _to_float(value: Any) -> float | None:
    if isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        return float(value)
    if isinstance(value, str):
        try:
            return float(value.replace(",", "."))
        except ValueError:
            return None
    return None


def _to_str(value: Any) -> str | None:
    if value is None:
        return None
    return str(value)


def parse_crypto(raw: Any) -> dict[str, CryptoCoin]:
    """crypto.json in CryptoCoin-Objekte umwandeln."""
    if not isinstance(raw, dict):
        raise InvalidData("crypto.json: Objekt erwartet")
    coins: dict[str, CryptoCoin] = {}
    for symbol, item in raw.items():
        if not isinstance(item, dict):
            _LOGGER.debug("crypto.json: Eintrag %s übersprungen", symbol)
            continue
        price = item.get("price")
        if not isinstance(price, dict):
            price = {"value": price}
        coins[str(symbol)] = CryptoCoin(
            symbol=str(symbol),
            name=_to_str(item.get("name")) or str(symbol),
            price=_to_float(price.get("value")),
            currency=_to_str(price.get("currency")),
            price_updated=_to_str(price.get("last_updated")),
            last_updated=_to_str(item.get("last_updated")),
            percent_change={
                period: _to_float(item[f"percent_change_{period}"])
                for period in CRYPTO_PERIODS
                if f"percent_change_{period}" in item
            },
            market_cap=_to_float(item.get("market_cap")),
            volume_24h=_to_float(item.get("volume_24h")),
        )
    return coins


def parse_funds(raw: Any) -> FundsData:
    """funds.json in Fund-Objekte umwandeln."""
    if not isinstance(raw, dict) or not isinstance(raw.get("shares"), dict):
        raise InvalidData("funds.json: Objekt mit 'shares' erwartet")
    funds: dict[str, Fund] = {}
    for key, item in raw["shares"].items():
        if not isinstance(item, dict):
            _LOGGER.debug("funds.json: Eintrag %s übersprungen", key)
            continue
        fund = Fund(
            key=str(key),
            name=_to_str(item.get("name")) or str(key),
            isin=_to_str(item.get("isin")),
            wkn=_to_str(item.get("wkn")),
        )
        stock = item.get("stock")
        if isinstance(stock, dict):
            for exchange_id, quote in stock.items():
                if not isinstance(quote, dict):
                    continue
                fund.quotes[str(exchange_id)] = Quote(
                    exchange_id=str(exchange_id),
                    exchange=_to_str(quote.get("boerse")) or f"Börse {exchange_id}",
                    price=_to_float(quote.get("price")),
                    price_change=_to_float(quote.get("price_change")),
                    percent_change=_to_float(quote.get("percent_change")),
                )
        funds[fund.key] = fund
    return FundsData(funds=funds, time=_to_str(raw.get("time")))


async def async_fetch_json(hass: HomeAssistant, base_url: str, filename: str) -> Any:
    """Eine JSON-Datei vom Server laden."""
    url = f"{base_url.rstrip('/')}/{filename}"
    session = async_get_clientsession(hass)
    try:
        async with asyncio.timeout(REQUEST_TIMEOUT):
            response = await session.get(url)
            response.raise_for_status()
            return await response.json(content_type=None)
    except (aiohttp.ClientError, TimeoutError) as err:
        raise CannotConnect(f"{url}: {err}") from err
    except ValueError as err:
        raise InvalidData(f"{url}: kein gültiges JSON") from err


class _BaseCoordinator[DataT](DataUpdateCoordinator[DataT]):
    """Gemeinsame Basis für beide Dateien."""

    filename: str

    def __init__(
        self, hass: HomeAssistant, entry: ConfigEntry, base_url: str, interval: timedelta
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {self.filename}",
            update_interval=interval,
        )
        self.base_url = base_url

    def _parse(self, raw: Any) -> DataT:
        raise NotImplementedError

    async def _async_update_data(self) -> DataT:
        try:
            raw = await async_fetch_json(self.hass, self.base_url, self.filename)
            return self._parse(raw)
        except (CannotConnect, InvalidData) as err:
            raise UpdateFailed(str(err)) from err


class CryptoCoordinator(_BaseCoordinator[dict[str, CryptoCoin]]):
    """Ruft crypto.json ab."""

    filename = CRYPTO_FILE

    def _parse(self, raw: Any) -> dict[str, CryptoCoin]:
        return parse_crypto(raw)


class FundsCoordinator(_BaseCoordinator[FundsData]):
    """Ruft funds.json ab."""

    filename = FUNDS_FILE

    def _parse(self, raw: Any) -> FundsData:
        return parse_funds(raw)
