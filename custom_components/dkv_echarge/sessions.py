"""Parse the charging sessions export (CSV) of the DKV web cockpit.

DKV does not document the columns, so they are matched by keywords
(English export is requested, German keywords are accepted as well).
"""

from __future__ import annotations

import csv
import io
import re
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta, tzinfo
from typing import Any

COLUMN_KEYWORDS: dict[str, tuple[tuple[str, ...], ...]] = {
    # each entry: tuple of alternatives, every alternative is a tuple of
    # words that all have to appear in the header
    "start": (("start",), ("begin",), ("beginn",)),
    "end": (("end",), ("ende",), ("stop",)),
    "energy": (("kwh",), ("energy",), ("energie",), ("consumption",), ("verbrauch",), ("menge",)),
    "price": (("price",), ("preis",), ("tarif",)),
    "amount": (
        ("reimbursement",),
        ("erstattung",),
        ("amount",),
        ("betrag",),
        ("total",),
        ("summe",),
        ("cost",),
        ("kosten",),
    ),
    "currency": (("currency",), ("währung",), ("waehrung",)),
    "duration": (("duration",), ("dauer",)),
    "card": (("card",), ("karte",)),
    "station": (("station",), ("charge point",), ("ladepunkt",), ("evse",)),
    "session_id": (("session", "id"), ("transaction",), ("vorgang",)),
    "settlement": (("settlement",), ("abrechnung",), ("status",)),
}

DATE_FORMATS = (
    "%Y-%m-%dT%H:%M:%S%z",
    "%Y-%m-%dT%H:%M:%S.%f%z",
    "%Y-%m-%dT%H:%M:%S",
    "%Y-%m-%d %H:%M:%S",
    "%Y-%m-%d %H:%M",
    "%d.%m.%Y %H:%M:%S",
    "%d.%m.%Y %H:%M",
    "%d/%m/%Y %H:%M:%S",
    "%d/%m/%Y %H:%M",
    "%m/%d/%Y %H:%M:%S",
    "%m/%d/%Y %I:%M %p",
    "%d.%m.%Y",
    "%Y-%m-%d",
)


@dataclass
class Session:
    """One charging session."""

    start: datetime | None = None
    end: datetime | None = None
    energy_kwh: float | None = None
    amount: float | None = None
    price: float | None = None
    currency: str | None = None
    duration_min: float | None = None
    # only set for transactions of the DKV cards (ev-wallet)
    context: str | None = None
    operator: str | None = None
    location: str | None = None
    evse_id: str | None = None
    price_status: str | None = None
    session_id: str | None = None
    street: str | None = None
    city: str | None = None
    country: str | None = None
    distance_km: float | None = None
    raw: dict[str, str] = field(default_factory=dict)

    def as_dict(self) -> dict[str, Any]:
        result: dict[str, Any] = {
            "start": self.start.isoformat() if self.start else None,
            "end": self.end.isoformat() if self.end else None,
            "energy_kwh": self.energy_kwh,
            "amount": self.amount,
            "price_per_kwh": self.price,
            "currency": self.currency,
            "duration_min": self.duration_min,
        }
        for key in ("context", "operator", "location", "evse_id", "price_status", "distance_km"):
            value = getattr(self, key)
            if value is not None:
                result[key] = value
        return result


def parse_number(value: str | None) -> float | None:
    """Parse 1.234,56 / 1,234.56 / 12,5 / '12.5 kWh' / '3,20 €'."""
    if value is None:
        return None
    text = re.sub(r"[^\d,.\-]", "", str(value))
    if not text or text in "-.,":
        return None
    if "," in text and "." in text:
        if text.rfind(",") > text.rfind("."):
            text = text.replace(".", "").replace(",", ".")
        else:
            text = text.replace(",", "")
    elif "," in text:
        text = text.replace(",", ".")
    try:
        return float(text)
    except ValueError:
        return None


def parse_datetime(value: str | None, tz: tzinfo) -> datetime | None:
    if not value:
        return None
    text = value.strip().replace("Z", "+00:00")
    try:
        result = datetime.fromisoformat(text)
    except ValueError:
        result = None
        for fmt in DATE_FORMATS:
            try:
                result = datetime.strptime(text, fmt)
                break
            except ValueError:
                continue
    if result is None:
        return None
    if result.tzinfo is None:
        result = result.replace(tzinfo=tz)
    return result


def parse_duration(value: str | None) -> float | None:
    """Return minutes from 'hh:mm(:ss)' or a plain number of minutes."""
    if not value:
        return None
    parts = value.strip().split(":")
    if len(parts) in (2, 3) and all(p.strip().isdigit() for p in parts):
        nums = [int(p) for p in parts] + [0]
        return nums[0] * 60 + nums[1] + nums[2] / 60
    return parse_number(value)


def map_columns(headers: list[str]) -> dict[str, str]:
    """Assign CSV headers to our fields. First match wins per field."""
    result: dict[str, str] = {}
    used: set[str] = set()
    # specific fields first so that e.g. "price per kWh" is not taken as energy
    order = ("session_id", "currency", "price", "duration", "start", "end",
             "energy", "amount", "card", "station", "settlement")
    for key in order:
        for header in headers:
            if header in used:
                continue
            low = header.lower()
            if key == "energy" and ("price" in low or "preis" in low or "/" in low):
                continue
            if key in ("start", "end") and not any(
                w in low for w in ("date", "time", "datum", "zeit", "start", "ende", "end")
            ):
                continue
            if any(all(w in low for w in alt) for alt in COLUMN_KEYWORDS[key]):
                result[key] = header
                used.add(header)
                break
    return result


def parse_csv(text: str, tz: tzinfo) -> tuple[list[Session], dict[str, str]]:
    """Parse the export. Returns sessions (oldest first) and the column map."""
    text = text.lstrip("\ufeff").strip()
    if not text:
        return [], {}
    sample = text[:4096]
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=";,\t")
    except csv.Error:
        dialect = csv.excel
        dialect.delimiter = ";" if sample.count(";") > sample.count(",") else ","
    reader = csv.DictReader(io.StringIO(text), dialect=dialect)
    headers = [h for h in (reader.fieldnames or []) if h]
    columns = map_columns(headers)
    sessions: list[Session] = []
    for row in reader:
        if not any((v or "").strip() for v in row.values() if isinstance(v, str)):
            continue
        get = lambda k, r=row: (r.get(columns[k]) or "").strip() if k in columns else None  # noqa: E731
        s = Session(
            start=parse_datetime(get("start"), tz),
            end=parse_datetime(get("end"), tz),
            energy_kwh=parse_number(get("energy")),
            amount=parse_number(get("amount")),
            price=parse_number(get("price")),
            currency=get("currency") or None,
            duration_min=parse_duration(get("duration")),
            raw={k: v for k, v in row.items() if isinstance(k, str)},
        )
        if s.currency is None and columns.get("amount"):
            m = re.search(r"(€|EUR|CHF|PLN|CZK|SEK|DKK|GBP|£)", get("amount") or "")
            s.currency = {"€": "EUR", "£": "GBP"}.get(m.group(1), m.group(1)) if m else None
        if s.duration_min is None and s.start and s.end:
            s.duration_min = round((s.end - s.start).total_seconds() / 60, 1)
        sessions.append(s)
    sessions.sort(key=lambda s: s.start or datetime.min.replace(tzinfo=tz))
    return sessions, columns


@dataclass
class Totals:
    count: int = 0
    energy_kwh: float = 0.0
    amount: float = 0.0

    def add(self, s: Session) -> None:
        self.count += 1
        self.energy_kwh += s.energy_kwh or 0.0
        self.amount += s.amount or 0.0

    def as_dict(self) -> dict[str, Any]:
        return {
            "count": self.count,
            "energy_kwh": round(self.energy_kwh, 3),
            "amount": round(self.amount, 2),
        }


def summarize(sessions: list[Session], today: date) -> dict[str, Totals]:
    """Totals for this month, last month, this year and the whole export."""
    first_this_month = today.replace(day=1)
    last_month_end = first_this_month - timedelta(days=1)
    first_last_month = last_month_end.replace(day=1)
    periods = {
        "month": Totals(),
        "last_month": Totals(),
        "year": Totals(),
        "all": Totals(),
    }
    for s in sessions:
        periods["all"].add(s)
        if not s.start:
            continue
        d = s.start.date()
        if d >= first_this_month:
            periods["month"].add(s)
        elif first_last_month <= d <= last_month_end:
            periods["last_month"].add(s)
        if d.year == today.year:
            periods["year"].add(s)
    return periods
