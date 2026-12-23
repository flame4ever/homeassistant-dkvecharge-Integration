import copy
from unittest.mock import patch

from homeassistant import config_entries
from homeassistant.core import HomeAssistant
from homeassistant.data_entry_flow import FlowResultType
from pytest_homeassistant_custom_component.common import MockConfigEntry

from custom_components.dkv_echarge.const import (
    DOMAIN, TOKEN_URL, URL_CARD_NUMBERS, URL_CHARGE_SESSIONS, URL_CHARGE_POINTS, URL_SERVICE_CARDS,
    URL_CUSTOMER_CURRENT, URL_SESSIONS_EXPORT, USERINFO_URL,
)

from .fixtures import CARD_NUMBERS, CARDS, CHARGE_POINTS, CSV, jwt


def _probe_404(aioclient_mock, tx=None):
    """Transactions of the DKV cards (none by default)."""
    aioclient_mock.get(URL_CARD_NUMBERS, json=CARD_NUMBERS)
    aioclient_mock.post(URL_CHARGE_SESSIONS, json=tx or {"evChargingSessions": [], "hasNext": False})


def _mock(aioclient_mock, cp=CHARGE_POINTS, refresh="eyJnew.r.t"):
    aioclient_mock.clear_requests()
    aioclient_mock.post(TOKEN_URL, json={
        "access_token": jwt(preferred_username="Thomas@Example.de"), "refresh_token": refresh})
    aioclient_mock.get(URL_CHARGE_POINTS, json=cp)
    aioclient_mock.get(URL_SERVICE_CARDS, json=CARDS)
    _probe_404(aioclient_mock)


async def test_config_flow(hass: HomeAssistant, aioclient_mock):
    _mock(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.MENU
    assert result["description_placeholders"]["helper_url"].endswith("/dkv-anmelde-helfer.zip")
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "manual"})
    assert result["type"] is FlowResultType.FORM
    assert "client_id=dkv-app" in result["description_placeholders"]["login_url"]
    with patch("custom_components.dkv_echarge.async_setup_entry", return_value=True):
        result = await hass.config_entries.flow.async_configure(
            result["flow_id"], {"redirect_url": "com.dkv-mobility.app://oauth2redirect?state=x&session_state=y&code=abc.def"})
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["refresh_token"] == "eyJnew.r.t"
    assert "cockpit_refresh_token" not in result["data"]
    assert result["result"].unique_id == "thomas@example.de"


async def test_wrong_url_error(hass: HomeAssistant, aioclient_mock):
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "manual"})
    result = await hass.config_entries.flow.async_configure(
        result["flow_id"], {"redirect_url": "https://my.dkv-mobility.com/dashboard?code=x"})
    assert result["errors"] == {"base": "wrong_url"}


async def test_setup_states_and_session_tracking(hass: HomeAssistant, aioclient_mock):
    _mock(aioclient_mock, refresh="eyJrotated.x.y")
    entry = MockConfigEntry(domain=DOMAIN, unique_id="thomas@example.de",
                            data={"refresh_token": "eyJold.x.y", "username": "thomas@example.de"})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.data["refresh_token"] == "eyJrotated.x.y"
    st = lambda e: hass.states.get(e).state  # noqa: E731
    assert st("sensor.dkv_wallbox_status") == "AVAILABLE"
    assert st("sensor.dkv_wallbox_electricity_price_contract") == "0.3125"
    assert hass.states.get("sensor.dkv_wallbox_electricity_price_contract").attributes["unit_of_measurement"] == "EUR/kWh"
    assert st("sensor.dkv_wallbox_reimbursement_current_period") == "38.58"
    assert st("sensor.dkv_wallbox_energy_this_month") == "0.0"
    assert st("sensor.dkv_wallbox_sessions_this_month") == "0"
    assert st("sensor.dkv_konto_connection_to_dkv") == "ok"
    assert st("binary_sensor.dkv_wallbox_charging") == "off"

    coordinator = entry.runtime_data
    # session starts
    cp = copy.deepcopy(CHARGE_POINTS)
    cp["chargePoints"][0]["activeSessionId"] = "S1"
    cp["chargePoints"][0]["reimbursement"] = {"consumption": 125.45, "currencyIsoCode": "EUR", "sum": 39.20}
    _mock(aioclient_mock, cp)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert st("binary_sensor.dkv_wallbox_charging") == "on"
    assert st("sensor.dkv_wallbox_sessions_this_month") == "1"
    # session ends, more energy booked
    cp2 = copy.deepcopy(cp)
    cp2["chargePoints"][0]["activeSessionId"] = None
    cp2["chargePoints"][0]["reimbursement"] = {"consumption": 133.45, "currencyIsoCode": "EUR", "sum": 41.70}
    _mock(aioclient_mock, cp2)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert st("binary_sensor.dkv_wallbox_charging") == "off"
    # the counter rise seen in the very poll that reports the start is not
    # attributed to the session (it may belong to the previous one)
    assert st("sensor.dkv_wallbox_last_session_energy") == "8.0"
    assert st("sensor.dkv_wallbox_energy_this_month") == "10.0"
    assert st("sensor.dkv_wallbox_reimbursement_this_month") == "3.12"
    assert st("sensor.dkv_wallbox_sessions_this_month") == "1"
    # new DKV period: counter resets
    cp3 = copy.deepcopy(cp2)
    cp3["chargePoints"][0]["reimbursement"] = {"consumption": 2.0, "currencyIsoCode": "EUR", "sum": 0.6}
    _mock(aioclient_mock, cp3)
    await coordinator.async_refresh()
    await hass.async_block_till_done()
    assert st("sensor.dkv_wallbox_energy_this_month") == "12.0"

    from custom_components.dkv_echarge.diagnostics import async_get_config_entry_diagnostics
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert "eyJ" not in str(diag)
    assert "transactions" in diag


async def test_endpoint_401_is_not_reauth(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.post(TOKEN_URL, json={"access_token": jwt(preferred_username="a"), "refresh_token": "eyJa.b.c"})
    aioclient_mock.get(URL_CHARGE_POINTS, json=CHARGE_POINTS)
    aioclient_mock.get(URL_SERVICE_CARDS, status=401)
    _probe_404(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a", data={"refresh_token": "eyJa.b.c", "username": "a"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert not hass.config_entries.flow.async_progress()
    assert hass.states.get("sensor.dkv_konto_connection_to_dkv").state == "teilweise"


async def test_auth_failure_starts_reauth(hass: HomeAssistant, aioclient_mock):
    aioclient_mock.post(TOKEN_URL, status=400, json={"error": "invalid_grant", "error_description": "Offline session not active"})
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a", data={"refresh_token": "eyJa.b.c", "username": "a"})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.SETUP_ERROR
    assert any(f["context"]["source"] == "reauth" for f in hass.config_entries.flow.async_progress())


async def test_cockpit_login_and_history(hass: HomeAssistant, aioclient_mock):
    _mock(aioclient_mock)
    aioclient_mock.get(URL_SESSIONS_EXPORT, text=CSV)
    aioclient_mock.get(URL_CUSTOMER_CURRENT, json={"customerUuid": "u1", "customerNumber": "1"})
    aioclient_mock.get(USERINFO_URL, json={"CUSTOMER_ID_CURRENT": "u0", "email": "x"})
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a", data={"refresh_token": "eyJa.b.c", "username": "a"})
    entry.add_to_hass(hass)
    await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    result = await hass.config_entries.options.async_init(entry.entry_id)
    assert result["type"] is FlowResultType.MENU
    result = await hass.config_entries.options.async_configure(result["flow_id"], {"next_step_id": "cockpit"})
    assert "client_id=dkv-orbit-app" in result["description_placeholders"]["login_url"]
    assert "auth%2Fcallback" in result["description_placeholders"]["login_url"]
    bad = await hass.config_entries.options.async_configure(
        result["flow_id"], {"redirect_url": "com.dkv-mobility.app://oauth2redirect?code=x"})
    assert bad["errors"] == {"base": "wrong_url_cockpit"}
    ok = await hass.config_entries.options.async_configure(
        bad["flow_id"], {"redirect_url": "https://my.dkv-mobility.com/auth/callback?state=s&session_state=t&code=c.o.de"})
    assert ok["type"] is FlowResultType.CREATE_ENTRY
    await hass.async_block_till_done()
    assert entry.data["cockpit_refresh_token"] == "eyJnew.r.t"
    st = lambda e: hass.states.get(e).state  # noqa: E731
    assert st("sensor.dkv_wallbox_sessions_last_month") == "1"
    assert st("sensor.dkv_wallbox_last_session_energy") == "1234.5"
    assert hass.states.get("sensor.dkv_wallbox_last_session_start").attributes["source"] == "dkv"
    assert hass.states.get("sensor.dkv_konto_connection_to_dkv").attributes["cockpit_login"] == "aktiv"
    call = [c for c in aioclient_mock.mock_calls if str(c[1]).startswith(URL_SESSIONS_EXPORT)][-1]
    assert call[1].query["format"] == "csv"
    assert call[3]["X-Customer-Ids"] == "u1"
    from custom_components.dkv_echarge.diagnostics import async_get_config_entry_diagnostics
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert "eyJ" not in str(diag)


async def test_cockpit_expiry_creates_repair(hass: HomeAssistant, aioclient_mock):
    from homeassistant.helpers import issue_registry as ir
    calls = {"n": 0}

    async def token(method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import AiohttpClientMockResponse
        if data.get("client_id") == "dkv-orbit-app":
            return AiohttpClientMockResponse(method, url, status=400, json={"error": "invalid_grant", "error_description": "Session not active"})
        calls["n"] += 1
        return AiohttpClientMockResponse(method, url, json={"access_token": jwt(preferred_username="a"), "refresh_token": "eyJa.b.c"})

    aioclient_mock.post(TOKEN_URL, side_effect=token)
    aioclient_mock.get(URL_CHARGE_POINTS, json=CHARGE_POINTS)
    aioclient_mock.get(URL_SERVICE_CARDS, json=CARDS)
    _probe_404(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a", data={
        "refresh_token": "eyJa.b.c", "username": "a", "cockpit_refresh_token": "eyJold.c.k"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    assert entry.state is config_entries.ConfigEntryState.LOADED
    assert ir.async_get(hass).async_get_issue(DOMAIN, f"cockpit_expired_{entry.entry_id}")
    assert hass.states.get("sensor.dkv_wallbox_status").state == "AVAILABLE"
    assert hass.states.get("sensor.dkv_konto_connection_to_dkv").attributes["cockpit_login"] == "abgelaufen"




async def test_cockpit_without_permission_stops_quietly(hass: HomeAssistant, aioclient_mock):
    from homeassistant.helpers import issue_registry as ir
    _mock(aioclient_mock)
    aioclient_mock.get(URL_SESSIONS_EXPORT, status=401)
    aioclient_mock.get(URL_CUSTOMER_CURRENT, json={"customerUuid": "u1"})
    aioclient_mock.get(USERINFO_URL, json={})
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a", data={
        "refresh_token": "eyJa.b.c", "username": "a", "cockpit_refresh_token": "eyJc.o.k"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    conn = hass.states.get("sensor.dkv_konto_connection_to_dkv")
    assert conn.attributes["cockpit_login"] == "keine Berechtigung"
    assert conn.state == "ok"
    assert not ir.async_get(hass).async_get_issue(DOMAIN, f"cockpit_expired_{entry.entry_id}")
    n = len([c for c in aioclient_mock.mock_calls if str(c[1]).startswith(URL_SESSIONS_EXPORT)])
    await entry.runtime_data.async_refresh()
    assert len([c for c in aioclient_mock.mock_calls if str(c[1]).startswith(URL_SESSIONS_EXPORT)]) == n


async def test_public_transactions(hass: HomeAssistant, aioclient_mock):
    from homeassistant.util import dt as dt_util

    from .fixtures import tx_page

    aioclient_mock.post(TOKEN_URL, json={"access_token": jwt(preferred_username="a"), "refresh_token": "eyJa.b.c"})
    aioclient_mock.get(URL_CHARGE_POINTS, json=CHARGE_POINTS)
    aioclient_mock.get(URL_SERVICE_CARDS, json=CARDS)
    _probe_404(aioclient_mock, tx_page(dt_util.now().date()))
    hass.config.latitude, hass.config.longitude = 50.84, 10.95  # Arnstadt
    from custom_components.dkv_echarge.geo import NOMINATIM_URL
    async def geo(method, url, data):
        from pytest_homeassistant_custom_component.test_util.aiohttp import (
            AiohttpClientMockResponse,
        )
        city = url.query.get("city")
        pos = {"Coburg": ("50.26", "10.96"), "Arnstadt": ("50.83", "10.94")}.get(city)
        return AiohttpClientMockResponse(method, url, json=[{"lat": pos[0], "lon": pos[1]}] if pos else [])
    aioclient_mock.get(NOMINATIM_URL, side_effect=geo)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a", data={"refresh_token": "eyJa.b.c", "username": "a"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()

    def st(e):
        return hass.states.get(e).state

    assert st("sensor.dkv_ladekarte_public_sessions_this_month") == "1"
    assert st("sensor.dkv_ladekarte_public_energy_this_month") == "47.47"
    assert st("sensor.dkv_ladekarte_public_cost_this_month") == "28.01"
    assert st("sensor.dkv_ladekarte_public_cost_last_month") == "7.5"
    last = hass.states.get("sensor.dkv_ladekarte_public_last_session")
    assert last.attributes["operator"] == "EnBW"
    assert len(last.attributes["recent_sessions"]) == 2
    assert st("sensor.dkv_ladekarte_home_energy_this_month") == "20.0"
    assert st("sensor.dkv_ladekarte_public_more_than_50_km_away_12_months") == "1"
    assert st("sensor.dkv_ladekarte_public_within_50_km_12_months") == "1"
    assert st("sensor.dkv_ladekarte_home_sessions_12_months") == "1"
    far = hass.states.get("sensor.dkv_ladekarte_public_more_than_50_km_away_12_months")
    assert far.attributes["share_percent"] == 33.3
    monthly = hass.states.get("sensor.dkv_wallbox_reimbursement_last_12_months").attributes["monthly"]
    assert len(monthly) == 12 and monthly[-1]["amount"] == 6.47
    assert st("sensor.dkv_ladekarte_home_reimbursement_this_month") == "6.47"
    assert hass.states.get("sensor.dkv_ladekarte_home_last_session").attributes["context"] == "HOME"
    # home sessions from DKV replace the self-recorded history
    assert st("sensor.dkv_wallbox_energy_this_month") == "20.0"
    assert hass.states.get("sensor.dkv_wallbox_last_session_start").attributes["source"] == "dkv"
    body = next(c[2] for c in aioclient_mock.mock_calls if c[0] == "POST" and "ev-charge-sessions" in str(c[1]))
    assert body["assignedCardIds"] == ["70431001000000001"]
    from custom_components.dkv_echarge.diagnostics import async_get_config_entry_diagnostics
    diag = await async_get_config_entry_diagnostics(hass, entry)
    assert "70431001000000001" not in str(diag)


async def test_dashboard(hass: HomeAssistant, aioclient_mock):
    from homeassistant.setup import async_setup_component

    from custom_components.dkv_echarge.dashboard import URL_PATH
    from homeassistant.components.lovelace.const import LOVELACE_DATA

    assert await async_setup_component(hass, "lovelace", {})
    _mock(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a", data={"refresh_token": "eyJa.b.c", "username": "a"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    dash = hass.data[LOVELACE_DATA].dashboards[URL_PATH]
    config = await dash.async_load(False)
    text = str(config)
    assert "sensor.dkv_wallbox_reimbursement_last_12_months" in text
    assert "sensor.dkv_ladekarte_public_more_than_50_km_away_12_months" in text
    # all templates render
    from homeassistant.helpers.template import Template
    for section in config["views"][0]["sections"]:
        for card in section["cards"]:
            if card["type"] == "markdown":
                Template(card["content"], hass).async_render()
    assert await hass.config_entries.async_unload(entry.entry_id)
    assert URL_PATH not in hass.data[LOVELACE_DATA].dashboards


async def test_config_flow_like_app(hass: HomeAssistant, aioclient_mock, hass_client_no_auth):
    """Browser returns via the Windows helper to the login view."""
    from urllib.parse import parse_qs, urlparse

    from homeassistant.setup import async_setup_component

    from custom_components.dkv_echarge.login_view import LOGIN_PATH

    assert await async_setup_component(hass, "http", {})
    hass.config.internal_url = "http://192.168.1.224:8123"
    _mock(aioclient_mock)
    result = await hass.config_entries.flow.async_init(DOMAIN, context={"source": config_entries.SOURCE_USER})
    result = await hass.config_entries.flow.async_configure(result["flow_id"], {"next_step_id": "auto"})
    assert result["type"] is FlowResultType.EXTERNAL_STEP
    query = parse_qs(urlparse(result["url"]).query)
    assert "prompt" not in query
    state = query["state"][0]
    assert state.startswith("ha1.")
    client = await hass_client_no_auth()
    with patch("custom_components.dkv_echarge.async_setup_entry", return_value=True):
        resp = await client.get(LOGIN_PATH, params={"state": "wrong", "code": "x"})
        assert "nicht zugeordnet" in await resp.text()
        resp = await client.get(LOGIN_PATH, params={"state": state, "session_state": "s", "code": "abc.def"})
        assert "erfolgreich" in await resp.text()
        result = await hass.config_entries.flow.async_configure(result["flow_id"])
    assert result["type"] is FlowResultType.CREATE_ENTRY
    assert result["data"]["refresh_token"] == "eyJnew.r.t"


def test_windows_helper_zip_matches_sources():
    """The downloadable ZIP must contain the current helper files (CRLF)."""
    import pathlib
    import zipfile

    folder = pathlib.Path(__file__).parent.parent / "tools" / "windows"
    with zipfile.ZipFile(folder / "dkv-anmelde-helfer.zip") as archive:
        assert sorted(archive.namelist()) == ["dkv-login.ps1", "install.cmd", "uninstall.cmd"]
        for name in archive.namelist():
            source = (folder / name).read_bytes().replace(b"\r\n", b"\n")
            assert archive.read(name) == source.replace(b"\n", b"\r\n")


async def test_card_blocks(hass: HomeAssistant, aioclient_mock, hass_ws_client):
    """The card gets the same cards as the ready-made dashboard."""
    from homeassistant.setup import async_setup_component

    assert await async_setup_component(hass, DOMAIN, {})
    client = await hass_ws_client(hass)
    await client.send_json_auto_id({"type": "dkv_echarge/blocks"})
    assert (await client.receive_json())["error"]["code"] == "not_loaded"

    _mock(aioclient_mock)
    entry = MockConfigEntry(domain=DOMAIN, unique_id="a", data={"refresh_token": "eyJa.b.c", "username": "a"})
    entry.add_to_hass(hass)
    assert await hass.config_entries.async_setup(entry.entry_id)
    await hass.async_block_till_done()
    await client.send_json_auto_id({"type": "dkv_echarge/blocks"})
    result = (await client.receive_json())["result"]
    assert {b for column in result["columns"] for b in column} == set(result["blocks"])
    assert result["blocks"]["totals"][1]["entity"] == "sensor.dkv_wallbox_reimbursement_last_12_months"
