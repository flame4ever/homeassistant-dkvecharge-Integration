from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.dkv_echarge.const import (
    DOMAIN, TOKEN_URL, URL_CHARGE_POINTS, URL_CUSTOMER_CURRENT, URL_HSRE_OVERVIEW,
    URL_SERVICE_CARDS, URL_SESSIONS_EXPORT,
)

from .fixtures import CARDS, CHARGE_POINTS, CSV, CUSTOMER, jwt


def _mock_all(aioclient_mock, refresh="eyJnew.r.t"):
    aioclient_mock.post(TOKEN_URL, json={
        "access_token": jwt(preferred_username="Thomas@Example.de"),
        "refresh_token": refresh})
    aioclient_mock.get(URL_CHARGE_POINTS, json=CHARGE_POINTS)
    aioclient_mock.get(URL_SERVICE_CARDS, json=CARDS)
    aioclient_mock.get(URL_CUSTOMER_CURRENT, json=CUSTOMER)
    aioclient_mock.get(URL_HSRE_OVERVIEW, json={"hsreOverviewStationOwnerV3": []})
    aioclient_mock.get(URL_SESSIONS_EXPORT, text=CSV)


async def test_config_flow(hass: HomeAssistant, aioclient_mock):
    _mock_all(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.FORM
    assert "openid-connect/auth" in result["description_placeholders"]["login_url"]
    with patch("custom_components.dkv_echarge.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"redirect_url": "com.dkv-mobility.app://oauth2redirect?state=x&session_state=y&code=abc.def"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["refresh_token"] == "eyJnew.r.t"
    assert result["result"].unique_id == "thomas@example.de"
    body = aioclient_mock.mock_calls[0][2]
    assert body["code"] == "abc.def" and body["grant_type"] == "authorization_code"


async def test_setup_and_states(hass: HomeAssistant, aioclient_mock):
    _mock_all(aioclient_mock, refresh="eyJrotated.x.y")
    entry = MockConfigEntry(domain=DOMAIN, unique_id="thomas@example.de",
                            data={"refresh_token": "eyJold.x.y", "username": "thomas@example.de"})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.data["refresh_token"] == "eyJrotated.x.y"

    states = {s.entity_id: s for s in hass.states.async_all() if s.entity_id.split(".")[1].startswith("garage")}
    for eid, s in sorted(states.items()):
        print(eid, s.state, s.attributes.get("unit_of_measurement"))
    assert states["sensor.garage_wallbox_status"].state == "AVAILABLE"
    assert states["sensor.garage_electricity_price_contract"].state == "0.3125"
    assert states["sensor.garage_electricity_price_contract"].attributes["unit_of_measurement"] == "EUR/kWh"
    assert states["sensor.garage_reimbursement_current_period"].state == "38.58"
    assert states["sensor.garage_charging_sessions_this_month"].state == "2"
    assert states["sensor.garage_energy_this_month"].state == "1244.5"
    assert states["sensor.garage_amount_last_month"].state == "6.41"
    assert states["sensor.garage_last_session_energy"].state == "1234.5"
    assert states["sensor.garage_max_charging_power"].state == "11.0"
    assert states["binary_sensor.garage_charging"].state == "off"
    assert states["sensor.garage_connection_to_dkv"].state == "ok"
    # web BFF got the customer header
    hsre_call = [c for c in aioclient_mock.mock_calls if str(c[1]).startswith(URL_HSRE_OVERVIEW)][0]
    assert hsre_call[3]["X-Customer-Ids"] == "uuid-1"

    from custom_components.dkv_echarge.diagnostics import async_get_config_entry_diagnostics
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert "eyJ" not in str(diag)
    assert diag["sessions_csv_rows"] == 3


async def test_web_part_missing(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.post(TOKEN_URL, json={"access_token": jwt(preferred_username="a"), "refresh_token": "eyJa.b.c"})
    aioclient_mock.get(URL_CHARGE_POINTS, json=CHARGE_POINTS)
    aioclient_mock.get(URL_SERVICE_CARDS, json=CARDS)
    aioclient_mock.get(URL_CUSTOMER_CURRENT, status=403)
    aioclient_mock.get(URL_HSRE_OVERVIEW, status=403)
    aioclient_mock.get(URL_SESSIONS_EXPORT, status=403)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a", data={"refresh_token": "eyJa.b.c", "username": "a"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert hass.states.get("sensor.garage_wallbox_status").state == "AVAILABLE"
    assert hass.states.get("sensor.garage_energy_this_month").state == "unavailable"
    assert hass.states.get("sensor.garage_connection_to_dkv").state == "teilweise"


async def test_auth_failure_starts_reauth(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.post(TOKEN_URL, status=400, json={"error": "invalid_grant"})
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a", data={"refresh_token": "eyJa.b.c", "username": "a"})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.SETUP_ERROR
    assert any(f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress())


async def test_endpoint_401_is_not_reauth(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.post(TOKEN_URL, json={"access_token": jwt(preferred_username="a"), "refresh_token": "eyJa.b.c"})
    aioclient_mock.get(URL_CHARGE_POINTS, status=401)
    aioclient_mock.get(URL_SERVICE_CARDS, json=CARDS)
    aioclient_mock.get(URL_CUSTOMER_CURRENT, status=401)
    aioclient_mock.get(URL_HSRE_OVERVIEW, status=401)
    aioclient_mock.get(URL_SESSIONS_EXPORT, status=401)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a", data={"refresh_token": "eyJa.b.c", "username": "a"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert not hass.config_entries.flow.async_progress()
