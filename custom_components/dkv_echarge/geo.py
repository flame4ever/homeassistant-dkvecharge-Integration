"""Distance of charging locations to the home wallbox.

DKV's transaction list has the address of a charging station but no
coordinates. The addresses of public stations are geocoded once with
OpenStreetMap Nominatim (1 request per second, results cached in the
Home Assistant storage), the home address is never sent.
"""

from __future__ import annotations

import asyncio
import logging
import math
from typing import Any

import aiohttp

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store

from .const import USER_AGENT

_LOGGER = logging.getLogger(__name__)

NOMINATIM_URL = "https://nominatim.openstreetmap.org/search"
MAX_LOOKUPS_PER_RUN = 20
RETRY_FAILED_AFTER_RUNS = 48


def haversine_km(a: tuple[float, float], b: tuple[float, float]) -> float:
    lat1, lon1, lat2, lon2 = map(math.radians, (*a, *b))
    h = (
        math.sin((lat2 - lat1) / 2) ** 2
        + math.cos(lat1) * math.cos(lat2) * math.sin((lon2 - lon1) / 2) ** 2
    )
    return 2 * 6371.0 * math.asin(math.sqrt(h))


def find_coordinates(data: Any) -> tuple[float, float] | None:
    """First latitude/longitude pair anywhere in a nested DKV answer."""
    if isinstance(data, dict):
        lat = data.get("latitude", data.get("lat"))
        lon = data.get("longitude", data.get("lon", data.get("lng")))
        try:
            if lat is not None and lon is not None and (float(lat), float(lon)) != (0.0, 0.0):
                return float(lat), float(lon)
        except (TypeError, ValueError):
            pass
        for value in data.values():
            found = find_coordinates(value)
            if found:
                return found
    elif isinstance(data, list):
        for value in data:
            found = find_coordinates(value)
            if found:
                return found
    return None


class Geocoder:
    """Address → coordinates with a persistent cache."""

    def __init__(self, hass: HomeAssistant, session: aiohttp.ClientSession) -> None:
        self._session = session
        self._store: Store[dict[str, Any]] = Store(hass, 1, "dkv_echarge.geocache")
        self._cache: dict[str, Any] = {}
        self._loaded = False
        self._runs = 0

    async def _load(self) -> None:
        if not self._loaded:
            self._cache = await self._store.async_load() or {}
            self._loaded = True

    @staticmethod
    def key(address: str | None, city: str | None, country: str | None) -> str:
        return "|".join((v or "").strip().lower() for v in (address, city, country))

    def get(self, key: str) -> tuple[float, float] | None:
        value = self._cache.get(key)
        if isinstance(value, list) and len(value) == 2:
            return value[0], value[1]
        return None

    async def resolve(self, wanted: list[tuple[str, str | None, str | None, str | None]]) -> None:
        """Look up keys that are not cached yet (limited per run)."""
        await self._load()
        self._runs += 1
        lookups = 0
        changed = False
        for key, address, city, country in wanted:
            cached = self._cache.get(key)
            if isinstance(cached, list):
                continue
            if isinstance(cached, int) and self._runs - cached < RETRY_FAILED_AFTER_RUNS:
                continue
            if lookups >= MAX_LOOKUPS_PER_RUN:
                break
            if lookups:
                await asyncio.sleep(1.1)  # Nominatim usage policy
            lookups += 1
            result = await self._lookup(address, city, country)
            self._cache[key] = list(result) if result else self._runs
            changed = True
        if changed:
            self._store.async_delay_save(lambda: self._cache, 5)

    async def _lookup(
        self, address: str | None, city: str | None, country: str | None
    ) -> tuple[float, float] | None:
        attempts = []
        if address and city:
            attempts.append({"street": address, "city": city})
        if city:
            attempts.append({"city": city})
        for params in attempts:
            query = {**params, "format": "jsonv2", "limit": "1"}
            if country and len(country) == 2:
                query["countrycodes"] = country.lower()
            try:
                async with self._session.get(
                    NOMINATIM_URL,
                    params=query,
                    headers={"User-Agent": USER_AGENT},
                    timeout=aiohttp.ClientTimeout(total=20),
                ) as resp:
                    if resp.status != 200:
                        _LOGGER.debug("Geocoding HTTP %s", resp.status)
                        return None
                    data = await resp.json(content_type=None)
            except (TimeoutError, aiohttp.ClientError, ValueError) as err:
                _LOGGER.debug("Geocoding fehlgeschlagen: %s", err)
                return None
            if data:
                try:
                    return float(data[0]["lat"]), float(data[0]["lon"])
                except (KeyError, IndexError, TypeError, ValueError):
                    return None
            await asyncio.sleep(1.1)
        return None
