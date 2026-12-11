"""Integration Stocks (bent.stocks): Krypto- und Wertpapierkurse aus JSON-Dateien."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import timedelta

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.helpers import device_registry as dr

from .const import (
    CONF_BASE_URL,
    CONF_CRYPTO,
    CONF_FUNDS,
    CONF_SCAN_INTERVAL,
    CONF_STALE_HOURS,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_STALE_HOURS,
    DOMAIN,
)
from .coordinator import CryptoCoordinator, FundsCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR, Platform.BINARY_SENSOR]


@dataclass(slots=True)
class BentStocksData:
    """Laufzeitdaten eines Config Entries."""

    crypto: CryptoCoordinator | None
    funds: FundsCoordinator | None


type BentStocksConfigEntry = ConfigEntry[BentStocksData]


def get_option(entry: ConfigEntry, key: str, default):
    """Option vor Einrichtungsdaten bevorzugen."""
    return entry.options.get(key, entry.data.get(key, default))


async def async_setup_entry(hass: HomeAssistant, entry: BentStocksConfigEntry) -> bool:
    """Config Entry einrichten."""
    base_url: str = entry.data[CONF_BASE_URL]
    interval = timedelta(
        minutes=get_option(entry, CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
    )
    stale_limit = timedelta(
        hours=get_option(entry, CONF_STALE_HOURS, DEFAULT_STALE_HOURS)
    )

    crypto = (
        CryptoCoordinator(hass, entry, base_url, interval, stale_limit)
        if get_option(entry, CONF_CRYPTO, True)
        else None
    )
    funds = (
        FundsCoordinator(hass, entry, base_url, interval, stale_limit)
        if get_option(entry, CONF_FUNDS, True)
        else None
    )

    for coordinator in (crypto, funds):
        if coordinator is not None:
            await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = BentStocksData(crypto=crypto, funds=funds)
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    entry.async_on_unload(entry.add_update_listener(_async_update_listener))
    return True


async def _async_update_listener(hass: HomeAssistant, entry: ConfigEntry) -> None:
    """Nach Änderung der Optionen neu laden."""
    await hass.config_entries.async_reload(entry.entry_id)


async def async_unload_entry(hass: HomeAssistant, entry: BentStocksConfigEntry) -> bool:
    """Config Entry entladen."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)


async def async_remove_config_entry_device(
    hass: HomeAssistant, entry: BentStocksConfigEntry, device: dr.DeviceEntry
) -> bool:
    """Gerät nur löschen lassen, wenn es nicht mehr in den Daten vorkommt."""
    data = entry.runtime_data
    for domain, identifier in device.identifiers:
        if domain != DOMAIN:
            continue
        if identifier == f"{entry.entry_id}_status":
            return False
        if identifier == f"{entry.entry_id}_crypto":
            return data.crypto is None
        if identifier.startswith(f"{entry.entry_id}_fund_"):
            key = identifier.removeprefix(f"{entry.entry_id}_fund_")
            return (
                data.funds is None
                or data.funds.data is None
                or key not in data.funds.data.funds
            )
    return True
