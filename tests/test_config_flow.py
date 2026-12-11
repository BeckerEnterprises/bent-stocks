"""Tests für den Config Flow."""

from __future__ import annotations

import aiohttp

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType

from custom_components.bent_stocks.const import (
    CONF_BASE_URL,
    CONF_CRYPTO,
    CONF_FUNDS,
    CONF_SCAN_INTERVAL,
    DOMAIN,
)

from .conftest import BASE_URL

USER_INPUT = {
    CONF_BASE_URL: BASE_URL + "/",
    CONF_CRYPTO: True,
    CONF_FUNDS: True,
    CONF_SCAN_INTERVAL: 5,
}


async def _start(hass: HomeAssistant):
    result = await hass.config_entries.flow.async_init(
        DOMAIN, context={"source": config_entries.SOURCE_USER}
    )
    assert result["type"] is FlowResultType.FORM
    return result


async def test_flow_success(hass: HomeAssistant, aioclient_mock, crypto_data, funds_data):
    aioclient_mock.get(f"{BASE_URL}/crypto.json", json=crypto_data)
    aioclient_mock.get(f"{BASE_URL}/funds.json", json=funds_data)
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    await hass.async_block_till_done()
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"][CONF_BASE_URL] == BASE_URL
    assert result["data"]["stale_hours"] == 96


async def test_flow_cannot_connect(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.get(f"{BASE_URL}/crypto.json", exc=aiohttp.ClientError())
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.FORM
    assert result["errors"] == {"base": "cannot_connect"}


async def test_flow_invalid_data(hass: HomeAssistant, aioclient_mock, crypto_data):
    aioclient_mock.get(f"{BASE_URL}/crypto.json", json=crypto_data)
    aioclient_mock.get(f"{BASE_URL}/funds.json", json=["kaputt"])
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["errors"] == {"base": "invalid_data"}


async def test_flow_no_selection(hass: HomeAssistant):
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {**USER_INPUT, CONF_CRYPTO: False, CONF_FUNDS: False}
    )
    assert result["errors"] == {"base": "no_selection"}


async def test_flow_already_configured(
    hass: HomeAssistant, aioclient_mock, crypto_data, funds_data
):
    aioclient_mock.get(f"{BASE_URL}/crypto.json", json=crypto_data)
    aioclient_mock.get(f"{BASE_URL}/funds.json", json=funds_data)
    result = await _start(hass)
    await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    await hass.async_block_till_done()
    result = await _start(hass)
    result = await hass.config_entries.flow.async_configure(result["flow_id"], USER_INPUT)
    assert result["type"] is FlowResultType.ABORT
    assert result["reason"] == "already_configured"
