"""Konstanten für die Integration Stocks (bent.stocks)."""

from __future__ import annotations

from typing import Final

DOMAIN: Final = "bent_stocks"

CONF_BASE_URL: Final = "base_url"
CONF_CRYPTO: Final = "crypto"
CONF_FUNDS: Final = "funds"
CONF_SCAN_INTERVAL: Final = "scan_interval"
CONF_STALE_HOURS: Final = "stale_hours"

DEFAULT_BASE_URL: Final = "https://data.becker.enterprises"
DEFAULT_SCAN_INTERVAL: Final = 5  # Minuten
MIN_SCAN_INTERVAL: Final = 1
# So lange bleiben die letzten gültigen Kurse sichtbar, wenn der Abruf scheitert.
DEFAULT_STALE_HOURS: Final = 96
MAX_STALE_HOURS: Final = 720

CRYPTO_FILE: Final = "crypto.json"
FUNDS_FILE: Final = "funds.json"

REQUEST_TIMEOUT: Final = 30  # Sekunden

ATTRIBUTION: Final = "Daten von data.becker.enterprises"
