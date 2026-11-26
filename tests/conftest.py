"""Gemeinsame Fixtures."""

from __future__ import annotations

import copy
from typing import Any

import pytest

BASE_URL = "https://data.example.test"

CRYPTO: dict[str, Any] = {
    "BTC": {
        "name": "Bitcoin",
        "price": {"value": 55282.63, "currency": "EUR", "last_updated": "2026-11-26T11:59:03.000Z"},
        "last_updated": "2026-11-26T11:59:33.049Z",
        "percent_change_1h": 0.08,
        "percent_change_24h": 3.75,
        "percent_change_7d": -4.83,
        "percent_change_30d": -24.08,
        "market_cap": 1114103053584.76,
        "volume_24h": 34775442076.76,
    },
    # DOGE im alten Format ohne Veränderungswerte
    "DOGE": {
        "name": "Dogecoin",
        "price": {"value": 0.0517, "currency": "EUR", "last_updated": "2026-11-26T11:59:03.000Z"},
        "last_updated": "2026-11-26T11:59:48.226Z",
    },
}

FUNDS: dict[str, Any] = {
    "shares": {
        "amazon": {
            "name": "Amazon.com Inc.",
            "isin": "US0231351067",
            "wkn": "906866",
            "stock": {
                "1": {"boerse": "Frankfurt", "price": 223.25, "price_change": 0.05, "percent_change": 0.02},
                "47": {"boerse": "Stuttgart", "price": 223, "price_change": -0.05, "percent_change": -0.02},
            },
        }
    },
    "time": "2026-11-26T12:06:28+01:00",
}


@pytest.fixture(autouse=True)
def auto_enable_custom_integrations(enable_custom_integrations):
    """Custom Integrations in allen Tests erlauben."""
    yield


@pytest.fixture
def crypto_data() -> dict[str, Any]:
    return copy.deepcopy(CRYPTO)


@pytest.fixture
def funds_data() -> dict[str, Any]:
    return copy.deepcopy(FUNDS)
