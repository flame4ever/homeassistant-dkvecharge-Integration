"""Charging transactions of the user's DKV cards ("Alle Transaktionen").

The DKV app shows them in an embedded web page that loads
ev-wallet/mobile/api/ev-charge-sessions/get-by-assigned-cards. Every entry
has an emobilityContext: ROAD (public charging), HOME (wallbox at home) or
WORK (at the employer).
"""

from __future__ import annotations

from datetime import tzinfo
from typing import Any

from .sessions import Session, parse_datetime

CONTEXT_PUBLIC = "ROAD"
CONTEXT_HOME = "HOME"
CONTEXT_WORK = "WORK"


def _num(value: Any) -> float | None:
    try:
        return None if value is None else float(value)
    except (TypeError, ValueError):
        return None


def _price_eur(raw: dict[str, Any]) -> float | None:
    """Price per kWh in the main currency (the app multiplies by 100 for ct)."""
    price = _num(raw.get("pricePerKWh"))
    if price is not None and price > 5:
        price = price / 100
    return price


def _amount_eur(raw: dict[str, Any], energy: float | None) -> float | None:
    """Total costs; guard against values in cents (more than 3 per kWh)."""
    amount = _num(raw.get("totalCosts"))
    if amount is None:
        amount = _num(raw.get("costsForKWh"))
    if amount and energy and amount / energy > 3:
        amount = amount / 100
    return amount


def parse_transaction(raw: dict[str, Any], tz: tzinfo) -> Session:
    location = raw.get("location") or {}
    energy = _num(raw.get("quantity"))
    session = Session(
        start=parse_datetime(raw.get("sessionStart"), tz),
        end=parse_datetime(raw.get("sessionEnd"), tz),
        energy_kwh=energy,
        amount=_amount_eur(raw, energy),
        price=_price_eur(raw),
        currency=raw.get("priceCurrency") or None,
        context=raw.get("emobilityContext") or None,
        operator=raw.get("cpoName") or None,
        location=", ".join(
            str(x) for x in (location.get("address"), location.get("city")) if x
        )
        or None,
        evse_id=raw.get("evseId") or None,
        price_status=raw.get("priceStatus") or None,
        session_id=raw.get("cdrId") or raw.get("transactionId") or None,
        street=location.get("address") or None,
        city=location.get("city") or None,
        country=location.get("country") or None,
    )
    if session.price is None and session.amount and session.energy_kwh:
        session.price = round(session.amount / session.energy_kwh, 4)
    if session.currency is None and session.amount is not None:
        session.currency = "EUR"
    if session.start:
        session.start = session.start.astimezone(tz)
    if session.end:
        session.end = session.end.astimezone(tz)
    if session.start and session.end:
        session.duration_min = round((session.end - session.start).total_seconds() / 60, 1)
    return session


def parse_transactions(items: list[dict[str, Any]], tz: tzinfo) -> list[Session]:
    """Parse and de-duplicate, oldest first."""
    seen: set[str] = set()
    result: list[Session] = []
    for raw in items:
        if not isinstance(raw, dict):
            continue
        s = parse_transaction(raw, tz)
        key = s.session_id or f"{s.start}-{s.evse_id}-{s.energy_kwh}"
        if key in seen:
            continue
        seen.add(key)
        result.append(s)
    result.sort(key=lambda s: (s.start or s.end).timestamp() if (s.start or s.end) else 0)
    return result


def by_context(sessions: list[Session], context: str) -> list[Session]:
    return [s for s in sessions if s.context == context]
