"""Tests für Sensoren und automatisches Hinzufügen."""

from __future__ import annotations

from datetime import timedelta

from pytest_homeassistant_custom_component.common import (
    MockConfigEntry,
    async_fire_time_changed,
)

from homeassistant.config_entries import ConfigEntryState
from homeassistant.const import STATE_UNAVAILABLE
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.util import dt as dt_util

from custom_components.bent_stocks.const import (
    CONF_BASE_URL,
    CONF_CRYPTO,
    CONF_FUNDS,
    CONF_SCAN_INTERVAL,
    DOMAIN,
)

from .conftest import BASE_URL


async def _setup(hass: HomeAssistant, **data) -> MockConfigEntry:
    entry = MockConfigEntry(
        domain=DOMAIN,
        unique_id=BASE_URL,
        data={
            CONF_BASE_URL: BASE_URL,
            CONF_CRYPTO: True,
            CONF_FUNDS: True,
            CONF_SCAN_INTERVAL: 5,
            **data,
        },
    )
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    return entry


def _mock(aioclient_mock, crypto, funds) -> None:
    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/crypto.json", json=crypto)
    aioclient_mock.get(f"{BASE_URL}/funds.json", json=funds)


async def _tick(hass: HomeAssistant) -> None:
    async_fire_time_changed(hass, dt_util.utcnow() + timedelta(minutes=6))
    await hass.async_block_till_done()


async def test_entities_created(hass: HomeAssistant, aioclient_mock, crypto_data, funds_data):
    _mock(aioclient_mock, crypto_data, funds_data)
    entry = await _setup(hass)
    assert entry.state is ConfigEntryState.LOADED

    btc = hass.states.get("sensor.cryptocurrencies_bitcoin")
    assert btc is not None
    assert float(btc.state) == 55282.63
    assert btc.attributes["unit_of_measurement"] == "EUR"
    assert btc.attributes["state_class"] == "measurement"
    assert btc.attributes["symbol"] == "BTC"

    price = hass.states.get("sensor.amazon_com_inc_price_frankfurt")
    assert price is not None and float(price.state) == 223.25
    assert price.attributes["isin"] == "US0231351067"
    change = hass.states.get("sensor.amazon_com_inc_change_stuttgart")
    assert float(change.state) == -0.05
    pct = hass.states.get("sensor.amazon_com_inc_change_percent_frankfurt")
    assert float(pct.state) == 0.02
    assert pct.attributes["unit_of_measurement"] == "%"

    # 2 Coins + 3 Veränderungs-Sensoren BTC + 1 Wertpapier x 2 Börsen x 3 Werte
    assert len(er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)) == 11


async def test_new_entries_added_automatically(
    hass: HomeAssistant, aioclient_mock, crypto_data, funds_data
):
    _mock(aioclient_mock, crypto_data, funds_data)
    entry = await _setup(hass)

    crypto_data["SOL"] = {"name": "Solana", "price": {"value": 64.5, "currency": "EUR"}}
    funds_data["shares"]["netflix"] = {
        "name": "Netflix Inc.",
        "isin": "US64110L1061",
        "wkn": "552484",
        "stock": {"1": {"boerse": "Frankfurt", "price": 54.2, "price_change": 0.14, "percent_change": 0.26}},
    }
    funds_data["shares"]["amazon"]["stock"]["99"] = {
        "boerse": "Xetra", "price": 224, "price_change": 1, "percent_change": 0.4
    }
    _mock(aioclient_mock, crypto_data, funds_data)
    await _tick(hass)

    assert float(hass.states.get("sensor.cryptocurrencies_solana").state) == 64.5
    assert float(hass.states.get("sensor.netflix_inc_price_frankfurt").state) == 54.2
    assert float(hass.states.get("sensor.amazon_com_inc_price_xetra").state) == 224
    assert len(er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)) == 18


async def test_removed_entry_unavailable(
    hass: HomeAssistant, aioclient_mock, crypto_data, funds_data
):
    _mock(aioclient_mock, crypto_data, funds_data)
    await _setup(hass)

    del crypto_data["DOGE"]
    del funds_data["shares"]["amazon"]["stock"]["47"]
    _mock(aioclient_mock, crypto_data, funds_data)
    await _tick(hass)

    assert hass.states.get("sensor.cryptocurrencies_dogecoin").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.amazon_com_inc_price_stuttgart").state == STATE_UNAVAILABLE
    assert hass.states.get("sensor.cryptocurrencies_bitcoin").state != STATE_UNAVAILABLE


async def test_server_down_then_recovers(
    hass: HomeAssistant, aioclient_mock, crypto_data, funds_data
):
    _mock(aioclient_mock, crypto_data, funds_data)
    await _setup(hass)

    aioclient_mock.clear_requests()
    aioclient_mock.get(f"{BASE_URL}/crypto.json", status=500)
    aioclient_mock.get(f"{BASE_URL}/funds.json", status=500)
    await _tick(hass)
    assert hass.states.get("sensor.cryptocurrencies_bitcoin").state == STATE_UNAVAILABLE

    _mock(aioclient_mock, crypto_data, funds_data)
    await _tick(hass)
    assert float(hass.states.get("sensor.cryptocurrencies_bitcoin").state) == 55282.63


async def test_only_crypto(hass: HomeAssistant, aioclient_mock, crypto_data):
    aioclient_mock.get(f"{BASE_URL}/crypto.json", json=crypto_data)
    entry = await _setup(hass, **{CONF_FUNDS: False})
    # BTC: Kurs + 3 Veränderungen, DOGE: nur Kurs
    assert len(er.async_entries_for_config_entry(er.async_get(hass), entry.entry_id)) == 5


async def test_setup_retry_when_offline(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.get(f"{BASE_URL}/crypto.json", status=500)
    aioclient_mock.get(f"{BASE_URL}/funds.json", status=500)
    entry = MockConfigEntry(
        domain=DOMAIN,
        data={CONF_BASE_URL: BASE_URL, CONF_CRYPTO: True, CONF_FUNDS: True, CONF_SCAN_INTERVAL: 5},
    )
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is ConfigEntryState.SETUP_RETRY


async def test_unload_and_options(hass: HomeAssistant, aioclient_mock, crypto_data, funds_data):
    _mock(aioclient_mock, crypto_data, funds_data)
    entry = await _setup(hass)

    result = await hass.config_entries.options.async_init(entry.entry_id)
    result = await hass.config_entries.options.async_configure(
        result["flow_id"], {CONF_CRYPTO: True, CONF_FUNDS: False, CONF_SCAN_INTERVAL: 10}
    )
    await hass.async_block_till_done()
    assert entry.options[CONF_SCAN_INTERVAL] == 10
    assert entry.runtime_data.funds is None

    assert await hass.config_entries.async_unload(entry.entry_id)
    assert entry.state is ConfigEntryState.NOT_LOADED


async def test_crypto_change_sensors(
    hass: HomeAssistant, aioclient_mock, crypto_data, funds_data
):
    _mock(aioclient_mock, crypto_data, funds_data)
    await _setup(hass)

    day = hass.states.get("sensor.cryptocurrencies_bitcoin_change_24_h")
    assert float(day.state) == 3.75
    assert day.attributes["unit_of_measurement"] == "%"
    assert day.attributes["icon"] == "mdi:trending-up"
    assert day.attributes["trend"] == "up"
    week = hass.states.get("sensor.cryptocurrencies_bitcoin_change_7_days")
    assert float(week.state) == -4.83
    assert week.attributes["icon"] == "mdi:trending-down"
    assert hass.states.get("sensor.cryptocurrencies_bitcoin_change_30_days") is not None

    btc = hass.states.get("sensor.cryptocurrencies_bitcoin")
    assert btc.attributes["percent_change_1h"] == 0.08
    assert btc.attributes["trend"] == "up"
    assert btc.attributes["market_cap"] == 1114103053584.76

    # Altes Format: keine Veränderungs-Sensoren, Kurs-Sensor ohne Trend
    assert hass.states.get("sensor.cryptocurrencies_dogecoin_change_24_h") is None
    assert "trend" not in hass.states.get("sensor.cryptocurrencies_dogecoin").attributes


async def test_crypto_change_sensors_appear_later(
    hass: HomeAssistant, aioclient_mock, crypto_data, funds_data
):
    """Liefert der Server die Felder erst später, entstehen die Sensoren dann."""
    _mock(aioclient_mock, crypto_data, funds_data)
    await _setup(hass)
    assert hass.states.get("sensor.cryptocurrencies_dogecoin_change_24_h") is None

    crypto_data["DOGE"]["percent_change_24h"] = -1.5
    _mock(aioclient_mock, crypto_data, funds_data)
    await _tick(hass)
    state = hass.states.get("sensor.cryptocurrencies_dogecoin_change_24_h")
    assert float(state.state) == -1.5
    assert state.attributes["icon"] == "mdi:trending-down"


async def test_fund_trend_icons_and_attributes(
    hass: HomeAssistant, aioclient_mock, crypto_data, funds_data
):
    _mock(aioclient_mock, crypto_data, funds_data)
    await _setup(hass)

    up = hass.states.get("sensor.amazon_com_inc_change_percent_frankfurt")
    assert up.attributes["icon"] == "mdi:trending-up"
    assert up.attributes["trend"] == "up"
    down = hass.states.get("sensor.amazon_com_inc_change_stuttgart")
    assert down.attributes["icon"] == "mdi:trending-down"

    price = hass.states.get("sensor.amazon_com_inc_price_frankfurt")
    assert "icon" not in price.attributes
    assert price.attributes["percent_change"] == 0.02
    assert price.attributes["price_change"] == 0.05
    assert price.attributes["trend"] == "up"

    funds_data["shares"]["amazon"]["stock"]["1"].update(
        {"price_change": 0, "percent_change": 0}
    )
    _mock(aioclient_mock, crypto_data, funds_data)
    await _tick(hass)
    flat = hass.states.get("sensor.amazon_com_inc_change_percent_frankfurt")
    assert flat.attributes["icon"] == "mdi:trending-neutral"
