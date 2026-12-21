import base64
import json
import time

CHARGE_POINTS = {
    "chargePoints": [
        {
            "activeSessionId": None,
            "chargePointId": "CP1",
            "chargingStationId": "ST1",
            "currentMonthActiveContracts": [
                {"approvalStatus": "APPROVED", "contractId": "C1", "currency": "EUR",
                 "price": 31.25, "subCurrency": "ct", "validFrom": "2026-01-01", "version": 1}
            ],
            "currentType": "AC",
            "hardwareInfo": {
                "chargePointModel": "P30", "chargePointVendor": "KEBA",
                "connectors": [{"maxElectricPower": 11000}], "evseUid": "E1",
                "firmwareVersion": "1.2.3",
            },
            "name": "Garage",
            "newContract": None,
            "plugs": ["TYPE_2"],
            "reimbursement": {"consumption": 123.45, "currencyIsoCode": "EUR", "sum": 38.58},
            "remoteStartStopCapable": True,
            "status": "AVAILABLE",
            "statusReceived": "2026-12-21T10:00:00Z",
        }
    ]
}
CARDS = {"data": [{"id": "K1", "cardShortHint": "…1234", "default": True, "type": "RFID"}]}
CUSTOMER = {"customerUuid": "uuid-1", "customerNumber": "123456"}
CSV = (
    "\ufeffSession ID;Start date;End date;Duration;Energy (kWh);Price per kWh;Reimbursement amount;Currency\n"
    "S1;01.11.2026 18:00:00;01.11.2026 21:30:00;03:30;20,5;0,3125;6,41;EUR\n"
    "S2;05.12.2026 07:00:00;05.12.2026 08:00:00;01:00;10,0;0,3125;3,13;EUR\n"
    "S3;20.12.2026 19:00:00;20.12.2026 23:15:00;04:15;1.234,5;0,3125;385,78;EUR\n"
)


def jwt(**claims):
    def enc(d):
        return base64.urlsafe_b64encode(json.dumps(d).encode()).decode().rstrip("=")
    claims.setdefault("exp", int(time.time()) + 300)
    return f"{enc({'alg': 'none'})}.{enc(claims)}.sig"


CARD_NUMBERS = {"serviceCards": [{"cardNumber": "70431001000000001"}]}


def tx_page(today):
    """Two public sessions (this month and last month) and one at home."""
    first = today.replace(day=1)
    last_month = (first - __import__("datetime").timedelta(days=3))
    return {
        "evChargingSessions": [
            {"cdrId": "c1", "emobilityContext": "ROAD", "cpoName": "EnBW",
             "location": {"country": "DE", "city": "Coburg", "address": "Niorter Str. 3"},
             "sessionStart": f"{first.isoformat()}T09:00:00Z", "sessionEnd": f"{first.isoformat()}T09:40:00Z",
             "cardNumber": "70431001000000001", "quantity": 47.47, "pricePerKWh": 0.59,
             "totalCosts": 28.01, "priceStatus": "ACTIVE", "priceCurrency": "EUR", "evseId": "DE*EBW*1"},
            {"cdrId": "c2", "emobilityContext": "ROAD", "cpoName": "DE*EWE",
             "location": {"country": "DE", "city": "Arnstadt", "address": "Alfred-Ley-Str. 6a"},
             "sessionStart": f"{last_month.isoformat()}T17:55:00Z", "sessionEnd": f"{last_month.isoformat()}T18:30:00Z",
             "cardNumber": "70431001000000001", "quantity": 12.72, "pricePerKWh": 59,
             "totalCosts": 750, "priceStatus": "ACTIVE", "priceCurrency": "EUR"},
            {"cdrId": "c3", "emobilityContext": "HOME", "cpoName": "Wallbox",
             "location": {"country": "DE", "city": "Home", "address": "x"},
             "sessionStart": f"{first.isoformat()}T20:00:00Z", "sessionEnd": f"{first.isoformat()}T23:00:00Z",
             "cardNumber": "70431001000000001", "quantity": 20.0, "pricePerKWh": 0.3233,
             "totalCosts": 6.47, "priceStatus": "ACTIVE", "priceCurrency": "EUR"},
        ],
        "total": 3, "page": 0, "perPage": 50, "hasPrev": False, "hasNext": False,
    }
