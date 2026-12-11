"""Config flow for Towngas."""

from __future__ import annotations

import logging
from typing import Any

import voluptuous as vol

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.helpers.aiohttp_client import async_get_clientsession
from homeassistant.helpers.selector import (
    TextSelector,
    TextSelectorConfig,
    TextSelectorType,
)

from .api import (
    TowngasApiClient,
    TowngasApiError,
    TowngasAuthError,
    TowngasConnectionError,
)
from .const import (
    CONF_ACCESS_TOKEN,
    CONF_ACCOUNT_NAME,
    CONF_ORG_CODE,
    CONF_REFRESH_TOKEN,
    CONF_SUBS_CODE,
    DEFAULT_ORG_CODE,
    DOMAIN,
    NAME,
)
from .model import parse_token_value

_LOGGER = logging.getLogger(__name__)


async def _validate_input(
    hass: HomeAssistant,
    *,
    access_token: str,
    refresh_token: str,
    org_code: str,
    subs_code: str,
    account_name: str,
) -> TowngasApiClient:
    token_json_access, token_json_refresh = parse_token_value(access_token)
    client = TowngasApiClient(
        session=async_get_clientsession(hass),
        access_token=token_json_access,
        refresh_token=refresh_token.strip() or token_json_refresh,
        org_code=org_code,
        subs_code=subs_code,
        account_name=account_name,
    )
    await client.async_validate()
    return client


class TowngasConfigFlow(config_entries.ConfigFlow, domain=DOMAIN):
    """Handle the Towngas setup and reauthentication flow."""

    VERSION = 1

    async def async_step_user(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Create an account entry."""
        errors: dict[str, str] = {}

        if user_input is not None:
            org_code = user_input[CONF_ORG_CODE].strip().upper()
            subs_code = user_input[CONF_SUBS_CODE].strip()
            refresh_token = user_input.get(CONF_REFRESH_TOKEN, "").strip()
            if not org_code or not subs_code:
                errors["base"] = "invalid_account"
            if not refresh_token:
                errors[CONF_REFRESH_TOKEN] = "refresh_token_required"
            if not errors:
                account_name = user_input.get(CONF_ACCOUNT_NAME, "").strip()
                try:
                    client = await _validate_input(
                        self.hass,
                        access_token=user_input[CONF_ACCESS_TOKEN],
                        refresh_token=refresh_token,
                        org_code=org_code,
                        subs_code=subs_code,
                        account_name=account_name,
                    )
                except TowngasAuthError:
                    errors["base"] = "invalid_auth"
                except TowngasConnectionError:
                    errors["base"] = "cannot_connect"
                except TowngasApiError as err:
                    _LOGGER.debug("Towngas validation failed: %s", err)
                    errors["base"] = "api_error"
                else:
                    await self.async_set_unique_id(f"{org_code}_{subs_code}")
                    self._abort_if_unique_id_configured()
                    return self.async_create_entry(
                        title=f"{NAME} {account_name or subs_code}",
                        data={
                            CONF_ACCESS_TOKEN: client.access_token,
                            CONF_REFRESH_TOKEN: client.refresh_token,
                            CONF_ORG_CODE: org_code,
                            CONF_SUBS_CODE: subs_code,
                            CONF_ACCOUNT_NAME: account_name,
                        },
                    )

        schema = vol.Schema(
            {
                vol.Required(
                    CONF_ORG_CODE, default=DEFAULT_ORG_CODE
                ): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.TEXT)
                ),
                vol.Required(CONF_SUBS_CODE): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.TEXT)
                ),
                vol.Required(CONF_ACCESS_TOKEN): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Required(CONF_REFRESH_TOKEN): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Optional(CONF_ACCOUNT_NAME, default=""): str,
            }
        )
        return self.async_show_form(
            step_id="user",
            data_schema=schema,
            errors=errors,
        )

    async def async_step_reauth(
        self, entry_data: dict[str, Any]
    ) -> config_entries.ConfigFlowResult:
        """Start token reauthentication."""
        return await self.async_step_reauth_confirm()

    async def async_step_reauth_confirm(
        self, user_input: dict[str, Any] | None = None
    ) -> config_entries.ConfigFlowResult:
        """Replace an expired access token."""
        errors: dict[str, str] = {}
        entry = self._get_reauth_entry()

        if user_input is not None:
            refresh_token = user_input.get(CONF_REFRESH_TOKEN, "").strip()
            if not refresh_token:
                errors[CONF_REFRESH_TOKEN] = "refresh_token_required"
            else:
                try:
                    client = await _validate_input(
                        self.hass,
                        access_token=user_input[CONF_ACCESS_TOKEN],
                        refresh_token=refresh_token,
                        org_code=entry.data[CONF_ORG_CODE],
                        subs_code=entry.data[CONF_SUBS_CODE],
                        account_name=entry.data.get(CONF_ACCOUNT_NAME, ""),
                    )
                except TowngasAuthError:
                    errors["base"] = "invalid_auth"
                except TowngasConnectionError:
                    errors["base"] = "cannot_connect"
                except TowngasApiError:
                    errors["base"] = "api_error"
                else:
                    self.hass.config_entries.async_update_entry(
                        entry,
                        data={
                            **entry.data,
                            CONF_ACCESS_TOKEN: client.access_token,
                            CONF_REFRESH_TOKEN: client.refresh_token,
                        },
                    )
                    await self.hass.config_entries.async_reload(entry.entry_id)
                    return self.async_abort(reason="reauth_successful")

        schema = vol.Schema(
            {
                vol.Required(CONF_ACCESS_TOKEN): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
                vol.Required(
                    CONF_REFRESH_TOKEN,
                    default=entry.data.get(CONF_REFRESH_TOKEN, ""),
                ): TextSelector(
                    TextSelectorConfig(type=TextSelectorType.PASSWORD)
                ),
            }
        )
        return self.async_show_form(
            step_id="reauth_confirm",
            data_schema=schema,
            errors=errors,
            description_placeholders={
                "name": entry.title,
                "account": entry.data[CONF_SUBS_CODE],
            },
        )
