"""Data update coordinator for DKV eCharge."""

from __future__ import annotations

import logging
from datetime import timedelta
from typing import Any

from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.exceptions import ConfigEntryAuthFailed
from homeassistant.helpers import issue_registry as ir
from homeassistant.helpers.update_coordinator import DataUpdateCoordinator, UpdateFailed
from homeassistant.util import dt as dt_util

from .api import DkvAuthError, DkvBlockedError, DkvClient, DkvError, DkvNotAvailable
from .const import (
    CONF_HISTORY_INTERVAL,
    CONF_SCAN_INTERVAL,
    DEFAULT_HISTORY_INTERVAL,
    DEFAULT_SCAN_INTERVAL,
    DOMAIN,
    TRANSACTIONS_DAYS,
    TRANSACTIONS_MAX_PAGES,
    TRANSACTIONS_PAGE_SIZE,
)
from .sessions import parse_csv, summarize
from .tracker import Tracker
from .transactions import CONTEXT_HOME, CONTEXT_PUBLIC, by_context, parse_transactions

_LOGGER = logging.getLogger(__name__)


class DkvCoordinator(DataUpdateCoordinator[dict[str, Any]]):
    """Polls the wallbox often, the service cards rarely."""

    def __init__(
        self,
        hass: HomeAssistant,
        entry: ConfigEntry,
        client: DkvClient,
        cockpit: DkvClient | None = None,
    ) -> None:
        scan = entry.options.get(CONF_SCAN_INTERVAL, DEFAULT_SCAN_INTERVAL)
        super().__init__(
            hass,
            _LOGGER,
            name=DOMAIN,
            update_interval=timedelta(seconds=scan),
            config_entry=entry,
        )
        self.client = client
        self.cockpit = cockpit
        self.cockpit_expired = False
        self.cockpit_no_access = False
        self._history_at = None
        self.tracker = Tracker(hass, entry.entry_id)
        self.slow_interval = timedelta(
            minutes=entry.options.get(CONF_HISTORY_INTERVAL, DEFAULT_HISTORY_INTERVAL)
        )
        self._slow_at = None
        self.data = {}
        self.options_snapshot: tuple = ()
        self.card_numbers: list[str] | None = None

    async def _async_setup(self) -> None:
        await self.tracker.async_load()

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
            ok = await self._part(data, "charge_points", self.client.get_charge_points())
            if self._slow_at is None or now - self._slow_at >= self.slow_interval:
                await self._part(data, "cards", self.client.get_service_cards())
                if await self._part(data, "transactions", self._fetch_transactions()):
                    self._summarize_transactions(data)
                self._slow_at = now
        except DkvAuthError as err:
            raise ConfigEntryAuthFailed(str(err)) from err
        except DkvBlockedError as err:
            raise UpdateFailed(str(err)) from err

        if self.cockpit and not self.cockpit_expired and not self.cockpit_no_access:
            await self._update_cockpit(data, now)

        if not ok and not data.get("charge_points"):
            raise UpdateFailed(data["errors"].get("charge_points", "Keine Daten"))
        if ok:
            self.tracker.update(self.charge_point_of(data))
        data["last_update"] = now
        return data

    async def _fetch_transactions(self) -> list[dict[str, Any]]:
        """All charging transactions of the user's cards (paged)."""
        if not self.card_numbers:
            self.card_numbers = await self.client.get_card_numbers()
        if not self.card_numbers:
            return []
        items: list[dict[str, Any]] = []
        for page in range(TRANSACTIONS_MAX_PAGES):
            result = await self.client.get_charge_sessions(
                self.card_numbers, page, TRANSACTIONS_PAGE_SIZE, TRANSACTIONS_DAYS
            )
            items.extend(result.get("evChargingSessions") or [])
            if not result.get("hasNext"):
                break
        return items

    def _summarize_transactions(self, data: dict[str, Any]) -> None:
        sessions = parse_transactions(
            data.get("transactions") or [], dt_util.get_default_time_zone()
        )
        today = dt_util.now().date()
        public = by_context(sessions, CONTEXT_PUBLIC)
        home = by_context(sessions, CONTEXT_HOME)
        data["tx_public"] = public
        data["tx_public_totals"] = summarize(public, today)
        data["tx_home"] = home
        data["tx_home_totals"] = summarize(home, today) if home else None
        data["tx_contexts"] = sorted({s.context or "?" for s in sessions})

    async def _update_cockpit(self, data: dict[str, Any], now) -> None:
        """Charging history via the web cockpit login (optional)."""
        assert self.cockpit
        try:
            # refresh on every cycle when due, keeps DKV's SSO session alive
            await self.cockpit.ensure_token()
            if self._history_at is None or now - self._history_at >= self.slow_interval:
                today = dt_util.now().date()
                first_last_month = (today.replace(day=1) - timedelta(days=1)).replace(day=1)
                start = min(today.replace(month=1, day=1), first_last_month)
                try:
                    data["sessions_csv"] = await self.cockpit.get_sessions_csv(
                        start.isoformat(), today.isoformat(), str(self.hass.config.time_zone)
                    )
                except DkvNotAvailable as err:
                    # login is valid, but this account may not see the home
                    # charging reimbursement area (drivers; only the fleet
                    # manager does). Stop asking, no repair notice.
                    _LOGGER.warning(
                        "DKV-Cockpit: keine Berechtigung für die Ladehistorie (%s). "
                        "Die Ladehistorie wird in Home Assistant mitgeschrieben.",
                        err,
                    )
                    self.cockpit_no_access = True
                    data["errors"].pop("sessions_csv", None)
                    return
                data["errors"].pop("sessions_csv", None)
                self._history_at = now
                sessions, columns = parse_csv(
                    data["sessions_csv"] or "", dt_util.get_default_time_zone()
                )
                data["csv_sessions"] = sessions
                data["csv_columns"] = columns
                data["csv_totals"] = summarize(sessions, today)
        except DkvAuthError as err:
            _LOGGER.warning("DKV-Cockpit-Anmeldung abgelaufen: %s", err)
            self.cockpit_expired = True
            data["errors"]["cockpit"] = "Cockpit-Anmeldung abgelaufen"
            for key in ("csv_sessions", "csv_totals"):
                data.pop(key, None)
            ir.async_create_issue(
                self.hass,
                DOMAIN,
                f"cockpit_expired_{self.config_entry.entry_id}",
                is_fixable=False,
                severity=ir.IssueSeverity.WARNING,
                translation_key="cockpit_expired",
            )
        except DkvError as err:
            data["errors"]["cockpit"] = str(err)

    @property
    def has_csv(self) -> bool:
        return bool((self.data or {}).get("csv_totals"))

    @staticmethod
    def charge_point_of(data: dict[str, Any]) -> dict[str, Any]:
        points = data.get("charge_points") or []
        return points[0] if points else {}

    @property
    def charge_point(self) -> dict[str, Any]:
        return self.charge_point_of(self.data or {})
