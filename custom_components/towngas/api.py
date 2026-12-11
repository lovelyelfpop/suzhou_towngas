"""Async client for the Towngas web portal."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable, Mapping
from datetime import datetime
import time
from typing import Any

import aiohttp

from .const import (
    BASE_URL,
    CLIENT_ID,
    CODE_CHECK_ROUTERS,
    CODE_OAUTH_TOKEN,
    CODE_QUERY_BILLS,
    CODE_QUERY_SUBS,
    DEFAULT_HISTORY_LIMIT,
)
from .model import TowngasSnapshot, normalize_snapshot


class TowngasError(Exception):
    """Base error for the Towngas integration."""


class TowngasConnectionError(TowngasError):
    """Raised when the portal cannot be reached."""


class TowngasAuthError(TowngasError):
    """Raised when the portal access token is invalid or expired."""


class TowngasApiError(TowngasError):
    """Raised when the portal returns an application error."""


TokenUpdateCallback = Callable[[str, str], Awaitable[None]]


class TowngasApiClient:
    """Minimal client for the portal's authenticated JSON API."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        access_token: str,
        refresh_token: str,
        org_code: str,
        subs_code: str,
        account_name: str,
        token_update_callback: TokenUpdateCallback | None = None,
        history_limit: int = DEFAULT_HISTORY_LIMIT,
    ) -> None:
        self._session = session
        self._access_token = access_token
        self._refresh_token = refresh_token
        self.org_code = org_code
        self.subs_code = subs_code
        self.account_name = account_name
        self._token_update_callback = token_update_callback
        self._history_limit = history_limit
        self._refresh_lock = asyncio.Lock()
        self._sequence = time.time_ns() // 1_000 % 10_000_000_000_000

    @property
    def access_token(self) -> str:
        """Return the current access token."""
        return self._access_token

    @property
    def refresh_token(self) -> str:
        """Return the current refresh token, when available."""
        return self._refresh_token

    def _next_sequence(self, code: int) -> str:
        self._sequence = (self._sequence + 1) % 10_000_000_000_000
        return (
            f"{code:05d}"
            f"{datetime.now().strftime('%Y%m%d%H%M%S')}"
            f"{self._sequence:013d}"
        )

    async def _request_json(
        self,
        method: str,
        path: str,
        code: int,
        *,
        data: Mapping[str, Any] | None = None,
        with_token: bool = True,
        allow_refresh: bool = True,
    ) -> dict[str, Any]:
        params: dict[str, Any] = {"seq": self._next_sequence(code)}
        if with_token:
            params["token"] = self._access_token
        else:
            params["client_id"] = CLIENT_ID

        payload: dict[str, Any] | None = None
        if method == "get":
            params.update(data or {})
        elif data is not None:
            payload = dict(data)

        try:
            request_options: dict[str, Any] = {
                "params": params,
                "headers": {
                    "Accept": "application/json, text/plain, */*",
                    "User-Agent": "towngas-home-assistant/0.3",
                },
                "timeout": aiohttp.ClientTimeout(total=30),
            }
            if payload is not None:
                request_options["json"] = payload
            async with self._session.request(
                method.upper(),
                f"{BASE_URL}{path}",
                **request_options,
            ) as response:
                if response.status >= 500:
                    raise TowngasConnectionError(
                        f"Towngas portal returned HTTP {response.status}"
                    )
                try:
                    body = await response.json(content_type=None)
                except (aiohttp.ContentTypeError, ValueError) as err:
                    raise TowngasApiError(
                        f"Towngas portal returned invalid JSON (HTTP {response.status})"
                    ) from err
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise TowngasConnectionError(
                "Unable to connect to the Towngas portal"
            ) from err

        if not isinstance(body, dict):
            raise TowngasApiError("Unexpected Towngas portal response")

        result_code = str(body.get("resultCode", ""))
        if result_code in {"20001", "40058", "20002"}:
            if allow_refresh and self._refresh_token:
                await self._async_refresh_access_token(self._access_token)
                return await self._request_json(
                    method,
                    path,
                    code,
                    data=data,
                    with_token=with_token,
                    allow_refresh=False,
                )
            raise TowngasAuthError("Towngas access token expired")

        if result_code not in {"", "0", "200"}:
            message = body.get("resultMsg") or body.get("message") or result_code
            raise TowngasApiError(f"Towngas portal error: {message}")

        return body

    async def _async_refresh_access_token(self, failed_access_token: str) -> None:
        """Refresh an expired token using the portal's OAuth endpoint."""
        async with self._refresh_lock:
            if self._access_token != failed_access_token:
                return
            if not self._refresh_token:
                raise TowngasAuthError("No Towngas refresh token is available")

            params = {
                "seq": self._next_sequence(CODE_OAUTH_TOKEN),
                "client_id": CLIENT_ID,
                "grant_type": "refresh_token",
                "refresh_token": self._refresh_token,
                "scope": "read write",
                "redirect_uri": f"{BASE_URL}/",
            }
            try:
                async with self._session.get(
                    f"{BASE_URL}/openapi/uv1/oauth/token",
                    params=params,
                    headers={
                        "Accept": "application/json, text/plain, */*",
                        "User-Agent": "towngas-home-assistant/0.3",
                    },
                    timeout=aiohttp.ClientTimeout(total=30),
                ) as response:
                    body = await response.json(content_type=None)
            except (aiohttp.ClientError, asyncio.TimeoutError, ValueError) as err:
                raise TowngasAuthError("Unable to refresh Towngas token") from err

            if not isinstance(body, dict):
                raise TowngasAuthError("Unexpected Towngas token refresh response")
            access_token = body.get("access_token") or body.get("token")
            if not access_token:
                raise TowngasAuthError(
                    body.get("error_description")
                    or body.get("resultMsg")
                    or body.get("error")
                    or "Towngas token refresh failed"
                )

            self._access_token = access_token
            self._refresh_token = (
                body.get("refresh_token") or self._refresh_token
            )
            if self._token_update_callback:
                await self._token_update_callback(
                    self._access_token, self._refresh_token
                )

    async def async_validate(self) -> None:
        """Validate account access and the selected customer number."""
        account = await self._request_json(
            "get",
            "/openapi/uv1/subs/querySubs",
            CODE_QUERY_SUBS,
            data={
                "subsCode": self.subs_code,
                "orgCode": self.org_code,
            },
        )
        if isinstance(account.get("datas"), list) and not account["datas"]:
            raise TowngasApiError("The Towngas account was not found")
        await self._request_json(
            "get",
            "/openapi/uv1/biz/checkRouters",
            CODE_CHECK_ROUTERS,
            data={
                "scene": "2003",
                "subsCode": self.subs_code,
                "orgCode": self.org_code,
            },
        )

    async def async_fetch_snapshot(self) -> TowngasSnapshot:
        """Fetch balance, arrears, and recent billing history."""
        account_params = {
            "scene": "2003",
            "subsCode": self.subs_code,
            "orgCode": self.org_code,
        }
        bill_params = {
            "subsCode": self.subs_code,
            "orgCode": self.org_code,
            "pageIndex": 1,
            "pageSize": self._history_limit,
        }

        account, bills = await asyncio.gather(
            self._request_json(
                "get",
                "/openapi/uv1/biz/checkRouters",
                CODE_CHECK_ROUTERS,
                data=account_params,
            ),
            self._request_json(
                "get",
                "/openapi/uv1/bill/queryBills",
                CODE_QUERY_BILLS,
                data=bill_params,
            ),
        )
        return normalize_snapshot(
            account_name=self.account_name,
            org_code=self.org_code,
            subs_code=self.subs_code,
            account_data=account,
            bill_data=bills,
        )
