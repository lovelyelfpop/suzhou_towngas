"""Set up the Towngas integration."""

from __future__ import annotations

from dataclasses import dataclass

from homeassistant.config_entries import ConfigEntry
from homeassistant.const import Platform
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.aiohttp_client import async_get_clientsession

from .api import TowngasApiClient
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_ACCOUNT_NAME,
    CONF_ORG_CODE,
    CONF_REFRESH_TOKEN,
    CONF_SUBS_CODE,
    DEFAULT_SCAN_INTERVAL,
)
from .coordinator import TowngasCoordinator

PLATFORMS: list[Platform] = [Platform.SENSOR]


@dataclass(slots=True)
class TowngasRuntimeData:
    """Runtime objects attached to a config entry."""

    client: TowngasApiClient
    coordinator: TowngasCoordinator


type TowngasConfigEntry = ConfigEntry[TowngasRuntimeData]


async def async_setup_entry(hass: HomeAssistant, entry: TowngasConfigEntry) -> bool:
    """Set up Towngas from a config entry."""
    refresh_token = entry.data.get(CONF_REFRESH_TOKEN, "").strip()
    if not refresh_token:
        raise ConfigEntryAuthFailed("A Towngas refresh token is required")

    async def _store_refreshed_tokens(access_token: str, refresh_token: str) -> None:
        hass.config_entries.async_update_entry(
            entry,
            data={
                **entry.data,
                CONF_ACCESS_TOKEN: access_token,
                CONF_REFRESH_TOKEN: refresh_token,
            },
        )

    client = TowngasApiClient(
        session=async_get_clientsession(hass),
        access_token=entry.data[CONF_ACCESS_TOKEN],
        refresh_token=refresh_token,
        org_code=entry.data[CONF_ORG_CODE],
        subs_code=entry.data[CONF_SUBS_CODE],
        account_name=entry.data.get(CONF_ACCOUNT_NAME, ""),
        token_update_callback=_store_refreshed_tokens,
        history_limit=12,
    )
    coordinator = TowngasCoordinator(
        hass,
        entry,
        client,
        update_interval=DEFAULT_SCAN_INTERVAL,
    )
    await coordinator.async_config_entry_first_refresh()

    entry.runtime_data = TowngasRuntimeData(
        client=client,
        coordinator=coordinator,
    )
    await hass.config_entries.async_forward_entry_setups(entry, PLATFORMS)
    return True


async def async_unload_entry(hass: HomeAssistant, entry: TowngasConfigEntry) -> bool:
    """Unload a Towngas config entry."""
    return await hass.config_entries.async_unload_platforms(entry, PLATFORMS)
