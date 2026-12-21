"""Charging history recorded by Home Assistant itself.

The DKV web backends with the charging history do not accept the token of
the DKV app. So the integration builds its own history from what the app
backend does deliver: the active session id and the reimbursement counters
(energy and amount of the current DKV period).
"""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any

from homeassistant.core import HomeAssistant
from homeassistant.helpers.storage import Store
from homeassistant.util import dt as dt_util

STORAGE_VERSION = 1
MAX_SESSIONS = 50
# DKV books the energy of a session with some delay. A finished session
# keeps collecting counter increases until the next one starts or this
# time has passed.
SETTLE_TIME = timedelta(hours=48)


def _month(d: datetime) -> str:
    return d.strftime("%Y-%m")


def _prev_month(d: datetime) -> str:
    first = d.replace(day=1)
    return _month(first - timedelta(days=1))


class Tracker:
    """Keeps lifetime counters, month snapshots and a session list."""

    def __init__(self, hass: HomeAssistant, entry_id: str) -> None:
        self._store: Store[dict[str, Any]] = Store(
            hass, STORAGE_VERSION, f"dkv_echarge.{entry_id}"
        )
        self.data: dict[str, Any] = {}

    async def async_load(self) -> None:
        self.data = await self._store.async_load() or {}
        self.data.setdefault("counter", {})  # last raw DKV values
        self.data.setdefault("lifetime", {"energy": 0.0, "amount": 0.0})
        self.data.setdefault("month_start", {})  # "YYYY-MM": lifetime snapshot
        self.data.setdefault("sessions", [])
        self.data.setdefault("active", None)
        self.data.setdefault("since", dt_util.utcnow().isoformat())

    def _save(self) -> None:
        self._store.async_delay_save(lambda: self.data, 10)

    # -- update ----------------------------------------------------------

    def update(self, charge_point: dict[str, Any]) -> None:
        if not charge_point:
            return
        now = dt_util.now()
        reimb = charge_point.get("reimbursement") or {}
        added = {"energy": 0.0, "amount": 0.0}
        for key, raw_key in (("energy", "consumption"), ("amount", "sum")):
            value = reimb.get(raw_key)
            if not isinstance(value, (int, float)):
                continue
            old = self.data["counter"].get(key)
            if old is not None:
                # a smaller value means DKV started a new period
                delta = value - old if value >= old else value
                if delta > 0:
                    self.data["lifetime"][key] += delta
                    added[key] = delta
            self.data["counter"][key] = value

        month = _month(now)
        if month not in self.data["month_start"]:
            self.data["month_start"][month] = dict(self.data["lifetime"])
            # keep 26 months
            for old_key in sorted(self.data["month_start"])[:-26]:
                del self.data["month_start"][old_key]

        self._track_session(charge_point, now, added)
        self._save()

    def _track_session(self, cp: dict[str, Any], now: datetime, added: dict) -> None:
        active_id = cp.get("activeSessionId")
        active = self.data["active"]
        sessions = self.data["sessions"]

        # energy booked after a session ended still belongs to it
        if sessions and not active:
            last = sessions[-1]
            end = dt_util.parse_datetime(last.get("end") or "")
            if end and now - end < SETTLE_TIME:
                last["energy_kwh"] = round(last.get("energy_kwh", 0) + added["energy"], 3)
                last["amount"] = round(last.get("amount", 0) + added["amount"], 2)

        if active_id and not active:
            self.data["active"] = {
                "id": str(active_id),
                "start": now.isoformat(),
                "energy_kwh": 0.0,
                "amount": 0.0,
            }
        elif active:
            active["energy_kwh"] = round(active["energy_kwh"] + added["energy"], 3)
            active["amount"] = round(active["amount"] + added["amount"], 2)
            if not active_id or str(active_id) != active["id"]:
                start = dt_util.parse_datetime(active["start"])
                session = {
                    "start": active["start"],
                    "end": now.isoformat(),
                    "duration_min": round((now - start).total_seconds() / 60, 1)
                    if start
                    else None,
                    "energy_kwh": active["energy_kwh"],
                    "amount": active["amount"],
                }
                sessions.append(session)
                del sessions[:-MAX_SESSIONS]
                self.data["active"] = None
                if active_id:  # directly a new session
                    self.data["active"] = {
                        "id": str(active_id),
                        "start": now.isoformat(),
                        "energy_kwh": 0.0,
                        "amount": 0.0,
                    }

    # -- read --------------------------------------------------------------

    def period(self, name: str, key: str) -> float | None:
        """Energy/amount for 'month', 'last_month' or 'year'."""
        now = dt_util.now()
        life = self.data["lifetime"][key]
        starts = self.data["month_start"]
        if name == "month":
            snap = starts.get(_month(now))
            return None if snap is None else life - snap[key]
        if name == "last_month":
            a = starts.get(_prev_month(now))
            b = starts.get(_month(now))
            return None if a is None or b is None else b[key] - a[key]
        if name == "year":
            year_keys = [k for k in starts if k.startswith(f"{now.year}-")]
            if not year_keys:
                return None
            return life - starts[min(year_keys)][key]
        return None

    def count(self, name: str) -> int:
        now = dt_util.now()
        month, prev, year = _month(now), _prev_month(now), str(now.year)
        n = 0
        for s in self.data["sessions"]:
            start = dt_util.parse_datetime(s["start"])
            if not start:
                continue
            start = dt_util.as_local(start)
            if name == "month" and _month(start) == month:
                n += 1
            elif name == "last_month" and _month(start) == prev:
                n += 1
            elif name == "year" and str(start.year) == year:
                n += 1
        if self.data["active"] and name in ("month", "year"):
            n += 1
        return n

    @property
    def last_session(self) -> dict[str, Any] | None:
        if self.data.get("active"):
            return {**self.data["active"], "end": None, "running": True}
        return self.data["sessions"][-1] if self.data["sessions"] else None

    @property
    def recent(self) -> list[dict[str, Any]]:
        return list(reversed(self.data["sessions"][-10:]))
