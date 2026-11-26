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
    },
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
