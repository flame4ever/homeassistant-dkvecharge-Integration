"""Data update coordinator for DKV eCharge."""

from __future__ import annotations

import logging
from datetime import date, datetime, timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import DkvAuthError, DkvBlockedError, DkvClient, DkvError
from .const import (
    CONF_HISTORY_INTERVAL,
    CONF_SCAN_INTERVAL,
    DEFAULT_HISTORY_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
)
from .sessions import parse_csv, summarize

_LOGGER = logging.getLogger(__name__)


class DkvCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the wallbox status often and the session history rarely."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry, client: DkvClient) -> None:
        scan = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan),
            config_entry=entry,
        )
        self.client = client
        self.history_interval = timedelta(
            minutes=entry.options.get(CONF_HISTORY_INTERVAL, DEFAULT_HISTORY_INTERVAL)
        )
        self._history_at: datetime | None = None
        self._slow_at: datetime | None = None
        self.data = {}
        self.force_history = False
        self.options_snapshot: tuple = ()

    async def _part(self, data: dict, key: str, coro) -> bool:
        """Run one request; keep the old value and note the error on failure."""
        try:
            data[key] = await coro
            data["errors"].pop(key, None)
            return True
        except DkvAuthError:
            raise
        except DkvError as err:
            if data["errors"].get(key) != str(err):
                _LOGGER.warning("DKV-Abruf %s fehlgeschlagen: %s", key, err)
            data["errors"][key] = str(err)
            data.setdefault(key, None)
        return False

    async def _async_update_data(self) -> dict[str, Any]:
        data: dict[str, Any] = dict(self.data or {})
        data.setdefault("errors", {})
        now = dt_util.utcnow()
        try:
            await self._part(data, "charge_points", self.client.get_charge_points())

            # slow data: cards, customer, web overview (every history interval)
            if self._slow_at is None or now - self._slow_at >= self.history_interval:
                await self._part(data, "cards", self.client.get_service_cards())
                await self._part(data, "customer", self.client.get_customer())
                await self._part(data, "hsre_overview", self.client.get_hsre_overview())
                self._slow_at = now

            if (
                self.force_history
                or self._history_at is None
                or now - self._history_at >= self.history_interval
            ):
                self.force_history = False
                if await self._part(data, "sessions_csv", self._fetch_history()):
                    self._history_at = now
        except DkvAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except DkvBlockedError as err:
            raise UpdateFailed(str(err)) from err

        parts = ("charge_points", "cards", "customer", "hsre_overview", "sessions_csv")
        if not any(data.get(p) for p in parts):
            raise UpdateFailed(f"Keine Daten von DKV: {data['errors']}")

        self._evaluate_history(data)
        data["last_update"] = now
        data["history_update"] = self._history_at
        return data

    async def _fetch_history(self) -> str:
        today = dt_util.now().date()
        first_last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
        start = min(date(today.year, 1, 1), first_last_month)
        return await self.client.get_sessions_csv(
            start.isoformat(), today.isoformat(), str(self.hass.config.time_zone)
        )

    def _evaluate_history(self, data: dict[str, Any]) -> None:
        text = data.get("sessions_csv")
        if not text:
            data.setdefault("sessions", [])
            data.setdefault("totals", {})
            return
        tz = dt_util.get_default_time_zone()
        sessions, columns = parse_csv(text, tz)
        data["sessions"] = sessions
        data["columns"] = columns
        data["totals"] = summarize(sessions, dt_util.now().date())

    # -- helpers for entities -------------------------------------------

    @property
    def charge_point(self) -> dict[str, Any]:
        points = (self.data or {}).get("charge_points") or []
        return points[0] if points else {}
