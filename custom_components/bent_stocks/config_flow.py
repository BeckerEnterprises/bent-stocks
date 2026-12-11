"""Config Flow für Stocks (bent.stocks)."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant.config_entries import (
    ConfigEntry,
    ConfigFlow,
    ConfigFlowResult,
    OptionsFlow,
)
from homeassistant.core import HomeAssistant, callback
from homeassistant.helpers import selector

from .const import (
    CONF_BASE_URL,
    CONF_CRYPTO,
    CONF_FUNDS,
    CONF_SCAN_INTERVAL,
    CONF_STALE_HOURS,
    CRYPTO_FILE,
    DEFAULT_BASE_URL,
    DEFAULT_SCAN_INTERVAL,
    DEFAULT_STALE_HOURS,
    DOMAIN,
    FUNDS_FILE,
    MAX_STALE_HOURS,
    MIN_SCAN_INTERVAL,
)
from .coordinator import (
    CannotConnect,
    InvalidData,
    async_fetch_json,
    parse_crypto,
    parse_funds,
)

_LOGGER = logging.getLogger(__name__)


async def _async_validate(
    hass: HomeAssistant, base_url: str, crypto: bool, funds: bool
) -> str | None:
    """Gewählte Dateien testweise laden. Gibt einen Fehlerschlüssel zurück."""
    if not crypto and not funds:
        return "no_selection"
    try:
        if crypto:
            parse_crypto(await async_fetch_json(hass, base_url, CRYPTO_FILE))
        if funds:
            parse_funds(await async_fetch_json(hass, base_url, FUNDS_FILE))
    except CannotConnect as err:
        _LOGGER.debug("Verbindung fehlgeschlagen: %s", err)
        return "cannot_connect"
    except InvalidData as err:
        _LOGGER.debug("Ungültige Daten: %s", err)
        return "invalid_data"
    return None


def _interval_selector() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=MIN_SCAN_INTERVAL,
            max=1440,
            step=1,
            unit_of_measurement="min",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


def _stale_selector() -> selector.NumberSelector:
    return selector.NumberSelector(
        selector.NumberSelectorConfig(
            min=1,
            max=MAX_STALE_HOURS,
            step=1,
            unit_of_measurement="h",
            mode=selector.NumberSelectorMode.BOX,
        )
    )


class BentStocksConfigFlow(ConfigFlow, domain=DOMAIN):
    """Einrichtung über die Oberfläche."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        if user_input is not None:
            base_url = user_input[CONF_BASE_URL].strip().rstrip("/")
            await self.async_set_unique_id(base_url.lower())
            self._abort_if_unique_id_configured()
            error = await _async_validate(
                self.hass, base_url, user_input[CONF_CRYPTO], user_input[CONF_FUNDS]
            )
            if error is None:
                return self.async_create_entry(
                    title="Stocks (bent.stocks)",
                    data={
                        CONF_BASE_URL: base_url,
                        CONF_CRYPTO: user_input[CONF_CRYPTO],
                        CONF_FUNDS: user_input[CONF_FUNDS],
                        CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                        CONF_STALE_HOURS: int(
                            user_input.get(CONF_STALE_HOURS, DEFAULT_STALE_HOURS)
                        ),
                    },
                )
            errors["base"] = error

        defaults = user_input or {}
        schema = vol.Schema(
            {
                vol.Required(
                    CONF_BASE_URL, default=defaults.get(CONF_BASE_URL, DEFAULT_BASE_URL)
                ): selector.TextSelector(
                    selector.TextSelectorConfig(type=selector.TextSelectorType.URL)
                ),
                vol.Required(
                    CONF_CRYPTO, default=defaults.get(CONF_CRYPTO, True)
                ): selector.BooleanSelector(),
                vol.Required(
                    CONF_FUNDS, default=defaults.get(CONF_FUNDS, True)
                ): selector.BooleanSelector(),
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=defaults.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): _interval_selector(),
                vol.Required(
                    CONF_STALE_HOURS,
                    default=defaults.get(CONF_STALE_HOURS, DEFAULT_STALE_HOURS),
                ): _stale_selector(),
            }
        )
        return self.async_show_form(step_id="user", data_schema=schema, errors=errors)

    @staticmethod
    @callback
    def async_get_options_flow(config_entry: ConfigEntry) -> OptionsFlow:
        return BentStocksOptionsFlow()


class BentStocksOptionsFlow(OptionsFlow):
    """Optionen nachträglich ändern."""

    async def async_step_init(
        self, user_input: dict[str, Any] | None = None
    ) -> ConfigFlowResult:
        errors: dict[str, str] = {}
        entry = self.config_entry

        def current(key: str, default: Any) -> Any:
            return entry.options.get(key, entry.data.get(key, default))

        if user_input is not None:
            if not user_input[CONF_CRYPTO] and not user_input[CONF_FUNDS]:
                errors["base"] = "no_selection"
            else:
                return self.async_create_entry(
                    data={
                        CONF_CRYPTO: user_input[CONF_CRYPTO],
                        CONF_FUNDS: user_input[CONF_FUNDS],
                        CONF_SCAN_INTERVAL: int(user_input[CONF_SCAN_INTERVAL]),
                        CONF_STALE_HOURS: int(
                            user_input.get(CONF_STALE_HOURS, DEFAULT_STALE_HOURS)
                        ),
                    }
                )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_CRYPTO, default=current(CONF_CRYPTO, True)
                ): selector.BooleanSelector(),
                vol.Required(
                    CONF_FUNDS, default=current(CONF_FUNDS, True)
                ): selector.BooleanSelector(),
                vol.Required(
                    CONF_SCAN_INTERVAL,
                    default=current(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL),
                ): _interval_selector(),
                vol.Required(
                    CONF_STALE_HOURS,
                    default=current(CONF_STALE_HOURS, DEFAULT_STALE_HOURS),
                ): _stale_selector(),
            }
        )
        return self.async_show_form(step_id="init", data_schema=schema, errors=errors)
