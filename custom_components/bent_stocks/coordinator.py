"""Datenabruf und Aufbereitung der JSON-Dateien."""

from __future__ import annotations

import asyncio
from dataclasses import dataclass, field, replace
from datetime import datetime, timedelta
import logging
from typing import Any

import aiohttp

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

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
    # True, wenn der Wert aus einem früheren Abruf stammt (Quelle gerade ohne Daten).
    stale: bool = False


@dataclass(slots=True)
class Quote:
    """Kurs eines Wertpapiers an einer Börse."""

    exchange_id: str
    exchange: str
    price: float | None
    price_change: float | None
    percent_change: float | None
    updated: str | None = None
    # True, wenn der Kurs aus einem früheren Abruf stammt (Server oder Integration).
    stale: bool = False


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
    # Vom Server gemeldete Abruffehler: [{"key", "boerse", "message"}]
    errors: list[dict[str, Any]] = field(default_factory=list)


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
                    updated=_to_str(quote.get("updated")),
                    stale=quote.get("stale") is True,
                )
        funds[fund.key] = fund
    errors = [e for e in raw.get("errors") or [] if isinstance(e, dict)]
    return FundsData(funds=funds, time=_to_str(raw.get("time")), errors=errors)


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
    """Gemeinsame Basis für beide Dateien.

    Scheitert ein Abruf oder fehlen einzelne Werte, bleiben die letzten gültigen
    Werte bis ``stale_limit`` sichtbar (markiert als veraltet). Probleme werden in
    ``problems`` gesammelt und über einen Problem-Sensor gemeldet.
    """

    filename: str

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        base_url: str,
        interval: timedelta,
        stale_limit: timedelta,
    ) -> None:
        super().__init__(
            hass,
            _LOGGER,
            config_entry=entry,
            name=f"{DOMAIN} {self.filename}",
            update_interval=interval,
        )
        self.base_url = base_url
        self.stale_limit = stale_limit
        self.last_success: datetime | None = None
        self.last_error: str | None = None

    def _parse(self, raw: Any) -> DataT:
        raise NotImplementedError

    def _apply_retention(self, data: DataT, now: datetime) -> DataT:
        return data

    def _data_problems(self) -> list[str]:
        return []

    @property
    def within_stale_limit(self) -> bool:
        """Letzter erfolgreicher Abruf liegt innerhalb der Frist."""
        return self.last_success is not None and (
            dt_util.utcnow() - self.last_success <= self.stale_limit
        )

    @property
    def problems(self) -> list[str]:
        """Aktuelle Probleme als lesbare Texte (leer = alles in Ordnung)."""
        problems: list[str] = []
        if not self.last_update_success:
            problems.append(f"Abruf von {self.filename} fehlgeschlagen: {self.last_error}")
        if self.data is not None:
            problems.extend(self._data_problems())
        return problems

    async def _async_refresh(self, *args: Any, **kwargs: Any) -> None:
        await super()._async_refresh(*args, **kwargs)
        # Home Assistant benachrichtigt bei wiederholten Fehlschlägen nur beim ersten Mal.
        # Die Entitäten müssen aber bei jedem Versuch prüfen, ob die Frist abgelaufen ist.
        if not self.last_update_success:
            self.async_update_listeners()

    async def _async_update_data(self) -> DataT:
        try:
            raw = await async_fetch_json(self.hass, self.base_url, self.filename)
            data = self._parse(raw)
        except (CannotConnect, InvalidData) as err:
            self.last_error = str(err)
            raise UpdateFailed(str(err)) from err
        now = dt_util.utcnow()
        self.last_success = now
        self.last_error = None
        return self._apply_retention(data, now)


class CryptoCoordinator(_BaseCoordinator[dict[str, CryptoCoin]]):
    """Ruft crypto.json ab."""

    filename = CRYPTO_FILE

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._cache: dict[str, tuple[CryptoCoin, datetime]] = {}

    def _parse(self, raw: Any) -> dict[str, CryptoCoin]:
        return parse_crypto(raw)

    def _apply_retention(
        self, data: dict[str, CryptoCoin], now: datetime
    ) -> dict[str, CryptoCoin]:
        for symbol, coin in data.items():
            if coin.price is not None:
                self._cache[symbol] = (coin, now)
        for symbol, (coin, seen) in list(self._cache.items()):
            current = data.get(symbol)
            if current is not None and current.price is not None:
                continue
            if now - seen <= self.stale_limit:
                data[symbol] = replace(coin, stale=True)
            else:
                del self._cache[symbol]
        return data

    def _data_problems(self) -> list[str]:
        stale = sorted(c.symbol for c in self.data.values() if c.stale)
        return [f"Veraltete Kurse: {', '.join(stale)}"] if stale else []


class FundsCoordinator(_BaseCoordinator[FundsData]):
    """Ruft funds.json ab."""

    filename = FUNDS_FILE

    def __init__(self, *args: Any, **kwargs: Any) -> None:
        super().__init__(*args, **kwargs)
        self._cache: dict[tuple[str, str], tuple[Fund, Quote, datetime]] = {}

    def _parse(self, raw: Any) -> FundsData:
        return parse_funds(raw)

    def _apply_retention(self, data: FundsData, now: datetime) -> FundsData:
        for fund in data.funds.values():
            for quote in fund.quotes.values():
                if quote.price is not None and not quote.stale:
                    self._cache[(fund.key, quote.exchange_id)] = (fund, quote, now)
        for (key, exchange_id), (fund, quote, seen) in list(self._cache.items()):
            current_fund = data.funds.get(key)
            current = current_fund.quotes.get(exchange_id) if current_fund else None
            if current is not None and current.price is not None:
                continue
            if now - seen > self.stale_limit:
                del self._cache[(key, exchange_id)]
                continue
            if current_fund is None:
                current_fund = replace(fund, quotes={})
                data.funds[key] = current_fund
            current_fund.quotes[exchange_id] = replace(quote, stale=True)
        return data

    def _data_problems(self) -> list[str]:
        problems = [
            f"Abruf {e.get('key')}/{e.get('boerse')} fehlgeschlagen: {e.get('message')}"
            for e in self.data.errors
        ]
        stale = sorted(
            f"{fund.name} ({quote.exchange})"
            for fund in self.data.funds.values()
            for quote in fund.quotes.values()
            if quote.stale
        )
        if stale:
            problems.append(f"Veraltete Kurse: {', '.join(stale)}")
        return problems
