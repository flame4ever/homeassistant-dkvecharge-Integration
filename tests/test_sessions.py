from datetime import date
from zoneinfo import ZoneInfo

from custom_components.dkv_echarge.sessions import parse_csv, parse_number, summarize

from .fixtures import CSV

TZ = ZoneInfo("Europe/Berlin")


def test_numbers():
    assert parse_number("1.234,56") == 1234.56
    assert parse_number("1,234.56") == 1234.56
    assert parse_number("12,5 kWh") == 12.5
    assert parse_number("3,20 €") == 3.2
    assert parse_number("") is None


def test_parse_and_summarize():
    sessions, cols = parse_csv(CSV, TZ)
    assert cols["energy"] == "Energy (kWh)"
    assert cols["price"] == "Price per kWh"
    assert cols["amount"] == "Reimbursement amount"
    assert cols["start"] == "Start date"
    assert len(sessions) == 3
    assert sessions[-1].energy_kwh == 1234.5
    assert sessions[-1].duration_min == 255
    t = summarize(sessions, date(2026, 12, 21))
    assert t["month"].count == 2
    assert round(t["month"].energy_kwh, 1) == 1244.5
    assert t["last_month"].count == 1
    assert t["year"].count == 3


def test_comma_csv_german_headers():
    text = ('"Startzeit","Endzeit","Verbrauch","Erstattungsbetrag"\n'
            '"2026-12-01T10:00:00Z","2026-12-01T11:00:00Z","7.5","2.34"\n')
    sessions, cols = parse_csv(text, TZ)
    assert cols == {"start": "Startzeit", "end": "Endzeit", "energy": "Verbrauch", "amount": "Erstattungsbetrag"}
    assert sessions[0].energy_kwh == 7.5 and sessions[0].duration_min == 60


def test_wrong_url_rejected():
    import pytest
    from custom_components.dkv_echarge.api import DkvWrongUrl, parse_login_input
    with pytest.raises(DkvWrongUrl):
        parse_login_input("https://my.dkv-mobility.com/?state=x&code=abc")
    assert parse_login_input("com.dkv-mobility.app://oauth2redirect?state=s&code=a.b") == ("code", "a.b")


def test_location_prefix_tolerated():
    from custom_components.dkv_echarge.api import parse_login_input
    raw = 'Location: com.dkv-mobility.app://oauth2redirect?state=s&amp;session_state=t&amp;code=a.b.c\n'
    assert parse_login_input(raw) == ("code", "a.b.c")
