"""Async client for the DKV backends used by the DKV app and web cockpit."""

from __future__ import annotations

import asyncio
import base64
import hashlib
import json
import logging
import secrets
import time
from collections.abc import Awaitable, Callable
from typing import Any
from urllib.parse import parse_qs, urlencode, urlparse

import aiohttp

from .const import (
    AUTH_URL,
    CLIENT_ID,
    EMOBILITY_CONTEXTS,
    REDIRECT_URI,
    SCOPE,
    TOKEN_URL,
    URL_CARD_NUMBERS,
    URL_CHARGE_POINTS,
    URL_CHARGE_SESSIONS,
    URL_CUSTOMER_CURRENT,
    URL_HSRE_OVERVIEW,
    URL_HSRE_SETTINGS,
    URL_HSRE_STATION_CONTRACTS,
    URL_SERVICE_CARDS,
    URL_SESSIONS_EXPORT,
    USER_AGENT,
    USERINFO_URL,
)

_LOGGER = logging.getLogger(__name__)

REFRESH_LEEWAY = 60
TIMEOUT = aiohttp.ClientTimeout(total=45)


class DkvError(Exception):
    """Generic DKV error."""


class DkvAuthError(DkvError):
    """Login is no longer valid, user has to log in again."""


class DkvBlockedError(DkvError):
    """Akamai in front of DKV turned the request away (HTTP 403)."""


class DkvWrongUrl(DkvError):
    """Pasted address is not the redirect of the DKV app client."""


class DkvNotAvailable(DkvError):
    """Endpoint not available for this account (404 / 403 from the BFF)."""


# ----------------------------------------------------------------------
# Login helpers (Authorization Code + PKCE, like the DKV app)
# ----------------------------------------------------------------------


def generate_pkce() -> tuple[str, str]:
    """Return (verifier, challenge) for S256 PKCE."""
    verifier = base64.urlsafe_b64encode(secrets.token_bytes(64)).decode().rstrip("=")
    challenge = (
        base64.urlsafe_b64encode(hashlib.sha256(verifier.encode()).digest())
        .decode()
        .rstrip("=")
    )
    return verifier, challenge


def build_authorize_url(
    state: str,
    challenge: str,
    client_id: str = CLIENT_ID,
    redirect_uri: str = REDIRECT_URI,
    scope: str = SCOPE,
    prompt: str | None = "login",
) -> str:
    """Build the DKV login link."""
    params = {
        "response_type": "code",
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "scope": scope,
        "state": state,
        "code_challenge": challenge,
        "code_challenge_method": "S256",
    }
    if prompt:
        params["prompt"] = prompt
    return f"{AUTH_URL}?{urlencode(params)}"


def parse_login_input(
    raw: str, redirect_uri: str = REDIRECT_URI
) -> tuple[str, str]:
    """Return ("code"|"refresh_token", value) from what the user pasted."""
    raw = (raw or "").strip().replace("&amp;", "&")
    # tolerate "Location: <redirect>..." or surrounding quotes
    pos = raw.find(redirect_uri.split("//")[0])
    if pos > 0:
        raw = raw[pos:]
    raw = raw.strip().strip('"').strip("'").split()[0] if raw.strip() else raw
    if raw.startswith("eyJ") and raw.count(".") >= 2:
        return "refresh_token", raw
    if "://" in raw and not raw.startswith(redirect_uri):
        raise DkvWrongUrl(raw.split("?", 1)[0])
    if "code=" in raw:
        query = urlparse(raw).query or raw.split("?", 1)[-1]
        code = parse_qs(query).get("code", [""])[0]
        if code:
            return "code", code
    if raw:
        return "code", raw
    raise DkvError("empty")


def decode_jwt(token: str | None) -> dict[str, Any]:
    """Decode the payload of a JWT without verifying it."""
    if not token or token.count(".") < 2:
        return {}
    payload = token.split(".")[1]
    payload += "=" * (-len(payload) % 4)
    try:
        return json.loads(base64.urlsafe_b64decode(payload.encode()))
    except (ValueError, TypeError):
        return {}


def describe_shape(data: Any, depth: int = 0) -> Any:
    """Structure of an answer (keys and types only, no values)."""
    if depth > 6:
        return "..."
    if isinstance(data, dict):
        return {k: describe_shape(v, depth + 1) for k, v in data.items()}
    if isinstance(data, list):
        return [describe_shape(data[0], depth + 1)] if data else []
    return type(data).__name__


# ----------------------------------------------------------------------
# Client
# ----------------------------------------------------------------------


class DkvClient:
    """Talks to DKV with the token of the DKV app."""

    def __init__(
        self,
        session: aiohttp.ClientSession,
        refresh_token: str,
        on_token_update: Callable[[str], Awaitable[None] | None] | None = None,
        client_id: str = CLIENT_ID,
        redirect_uri: str = REDIRECT_URI,
    ) -> None:
        self.client_id = client_id
        self.redirect_uri = redirect_uri
        self._session = session
        self.refresh_token = refresh_token
        self.access_token: str | None = None
        self._on_token_update = on_token_update
        self._lock = asyncio.Lock()
        self._customer: dict[str, Any] | None = None
        self.shapes: dict[str, Any] = {}
        self.userinfo_keys: list[str] = []

    # -- tokens ---------------------------------------------------------

    @property
    def claims(self) -> dict[str, Any]:
        return decode_jwt(self.access_token)

    async def exchange_code(self, code: str, verifier: str) -> None:
        await self._token_request(
            {
                "grant_type": "authorization_code",
                "client_id": self.client_id,
                "code": code,
                "redirect_uri": self.redirect_uri,
                "code_verifier": verifier,
            }
        )

    async def refresh(self) -> None:
        await self._token_request(
            {
                "grant_type": "refresh_token",
                "client_id": self.client_id,
                "refresh_token": self.refresh_token,
            }
        )

    async def _token_request(self, data: dict[str, str]) -> None:
        try:
            async with self._session.post(
                TOKEN_URL, data=data, timeout=TIMEOUT, headers={"User-Agent": USER_AGENT}
            ) as resp:
                text = await resp.text()
                if resp.status == 403 and "Access Denied" in text:
                    raise DkvBlockedError("DKV hat die Anfrage abgewiesen (403)")
                if resp.status in (400, 401):
                    try:
                        err = json.loads(text)
                        detail = f"{err.get('error')}: {err.get('error_description')}"
                    except ValueError:
                        detail = text[:120]
                    _LOGGER.warning(
                        "DKV-Token-Endpunkt lehnt ab (%s, HTTP %s): %s",
                        data.get("grant_type"), resp.status, detail,
                    )
                    raise DkvAuthError(detail)
                if resp.status != 200:
                    raise DkvError(f"Token-Endpunkt HTTP {resp.status}")
                result = json.loads(text)
        except (aiohttp.ClientError, asyncio.TimeoutError) as err:
            raise DkvError(f"DKV nicht erreichbar: {err}") from err
        self.access_token = result.get("access_token")
        new_refresh = result.get("refresh_token")
        if not self.access_token or not new_refresh:
            raise DkvError("Unerwartete Token-Antwort")
        if new_refresh != self.refresh_token:
            self.refresh_token = new_refresh
            if self._on_token_update:
                res = self._on_token_update(new_refresh)
                if asyncio.iscoroutine(res):
                    await res

    async def ensure_token(self) -> None:
        async with self._lock:
            await self._ensure_token()

    async def _ensure_token(self) -> None:
        exp = self.claims.get("exp", 0)
        if not self.access_token or exp - REFRESH_LEEWAY < time.time():
            await self.refresh()

    # -- requests -------------------------------------------------------

    async def _request(
        self,
        url: str,
        *,
        params: dict[str, str] | None = None,
        headers: dict[str, str] | None = None,
        as_text: bool = False,
        customer_scoped: bool = False,
        json_body: Any = None,
    ) -> Any:
        async with self._lock:
            await self._ensure_token()
        if customer_scoped:
            uuid = await self.customer_id()
            headers = dict(headers or {})
            if uuid:
                headers["X-Customer-Ids"] = str(uuid)
        for attempt in (1, 2):
            hdrs = {
                "Authorization": f"Bearer {self.access_token}",
                "Accept": "application/json",
                "User-Agent": USER_AGENT,
                **(headers or {}),
            }
            try:
                method = "POST" if json_body is not None else "GET"
                async with self._session.request(
                    method, url, params=params, headers=hdrs, json=json_body, timeout=TIMEOUT
                ) as resp:
                    body = await resp.text()
                    status = resp.status
            except (aiohttp.ClientError, asyncio.TimeoutError) as err:
                raise DkvError(f"DKV nicht erreichbar: {err}") from err
            if status == 401 and attempt == 1:
                async with self._lock:
                    await self.refresh()
                continue
            break
        name = url.rsplit("/apidnext/", 1)[-1]
        if status == 401:
            # The token was just refreshed successfully, so the login itself is
            # fine: this endpoint does not accept the app token. Not a reason
            # to ask the user to log in again.
            raise DkvNotAvailable(f"{name}: nicht autorisiert (401)")
        if status == 403:
            if "Access Denied" in body:
                raise DkvBlockedError(f"{name}: von DKV abgewiesen (403)")
            raise DkvNotAvailable(f"{name}: keine Berechtigung (403)")
        if status == 404:
            raise DkvNotAvailable(f"{name}: nicht vorhanden (404)")
        if status >= 400:
            raise DkvError(f"{name}: HTTP {status}")
        if as_text:
            return body
        data = json.loads(body) if body else None
        shape = describe_shape(data)
        if self.shapes.get(name) != shape:
            self.shapes[name] = shape
            _LOGGER.debug("API-Struktur %s: %s", name, json.dumps(shape))
        return data

    # -- endpoints ------------------------------------------------------

    async def get_charge_points(self) -> list[dict[str, Any]]:
        data = await self._request(URL_CHARGE_POINTS)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("chargePoints") or [data]
        return []

    async def get_service_cards(self) -> list[dict[str, Any]]:
        data = await self._request(URL_SERVICE_CARDS)
        if isinstance(data, list):
            return data
        if isinstance(data, dict):
            return data.get("cards") or data.get("data") or [data]
        return []

    async def get_card_numbers(self) -> list[str]:
        """Full numbers (PAN) of the user's DKV cards."""
        data = await self._request(URL_CARD_NUMBERS)
        cards = data.get("serviceCards") if isinstance(data, dict) else data
        return [
            str(c["cardNumber"]) for c in cards or [] if isinstance(c, dict) and c.get("cardNumber")
        ]

    async def get_charge_sessions(
        self, card_numbers: list[str], page: int, per_page: int, days: int
    ) -> dict[str, Any]:
        """One page of charging transactions of the given cards."""
        data = await self._request(
            URL_CHARGE_SESSIONS,
            params={"page": str(page), "per-page": str(per_page), "time-range": str(days)},
            json_body={
                "assignedCardIds": card_numbers,
                "emobilityContexts": list(EMOBILITY_CONTEXTS),
            },
        )
        return data if isinstance(data, dict) else {}

    async def customer_id(self) -> str | None:
        """Customer UUID for the X-Customer-Ids header of the web backends.

        The web cockpit takes it from the user info (CUSTOMER_ID_CURRENT) and
        later from customer-search-service/customers/current.
        """
        if self._customer is not None:
            return self._customer.get("customerUuid")
        found: str | None = None
        claim = self.claims.get("CUSTOMER_ID_CURRENT")
        if isinstance(claim, str) and claim not in ("", "undefined"):
            found = claim
        if not found:
            try:
                info = await self._request(USERINFO_URL)
                value = (info or {}).get("CUSTOMER_ID_CURRENT")
                if isinstance(value, str) and value not in ("", "undefined"):
                    found = value
                self.userinfo_keys = sorted((info or {}).keys())
            except DkvNotAvailable:
                pass
        try:
            headers = {"X-Customer-Ids": found} if found else None
            current = await self._request(URL_CUSTOMER_CURRENT, headers=headers) or {}
            found = current.get("customerUuid") or found
        except DkvNotAvailable as err:
            _LOGGER.debug("customers/current: %s", err)
        self._customer = {"customerUuid": found}
        return found

    async def get_customer(self) -> dict[str, Any]:
        await self.customer_id()
        return self._customer or {}

    async def get_hsre_overview(self) -> Any:
        return await self._request(URL_HSRE_OVERVIEW, customer_scoped=True)

    async def get_hsre_settings(self) -> Any:
        return await self._request(URL_HSRE_SETTINGS, customer_scoped=True)

    async def get_station_contracts(self, station_id: str, charge_point_id: str) -> Any:
        return await self._request(
            URL_HSRE_STATION_CONTRACTS,
            params={"station-id": station_id, "charge-point-id": charge_point_id},
            customer_scoped=True,
        )

    async def get_sessions_csv(
        self, date_from: str, date_to: str, time_zone: str
    ) -> str:
        return await self._request(
            URL_SESSIONS_EXPORT,
            params={
                "dateFrom": date_from,
                "dateTo": date_to,
                "format": "csv",
                "timeZone": time_zone,
            },
            headers={"Accept": "text/csv", "Accept-Language": "en"},
            as_text=True,
            customer_scoped=True,
        )
