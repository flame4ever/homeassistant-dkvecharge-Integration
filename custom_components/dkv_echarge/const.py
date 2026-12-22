"""Constants for the DKV eCharge integration."""

from __future__ import annotations

DOMAIN = "dkv_echarge"

# Keycloak of DKV. The client "dkv-app" is the one the official DKV mobile
# app uses. It allows the scope offline_access, which yields a long-lived
# refresh token for unattended polling (finding from the MIT-licensed
# DKV@Home integration by wirkaufenfair).
KEYCLOAK_BASE = "https://my.dkv-mobility.com/auth/realms/dkv/protocol/openid-connect"
AUTH_URL = f"{KEYCLOAK_BASE}/auth"
TOKEN_URL = f"{KEYCLOAK_BASE}/token"
USERINFO_URL = f"{KEYCLOAK_BASE}/userinfo"
CLIENT_ID = "dkv-app"
REDIRECT_URI = "com.dkv-mobility.app://oauth2redirect"
SCOPE = "openid email profile offline_access"

# Web cockpit client (my.dkv-mobility.com). Only this client may use the
# BFF with the charging history. It does not allow offline_access, so its
# login lasts as long as DKV's SSO session. /auth/callback is a static page
# that leaves the code alone, so it can be copied from the address bar.
COCKPIT_CLIENT_ID = "dkv-orbit-app"
COCKPIT_REDIRECT_URI = "https://my.dkv-mobility.com/auth/callback"
COCKPIT_SCOPE = "openid"

GATEWAY = "https://my.dkv-mobility.com/apidnext/"
# Mobile app backend (DKV@Home wallbox).
MOBILE_API = f"{GATEWAY}emobility/at-home/mobile/api/"
URL_CHARGE_POINTS = f"{MOBILE_API}overview/v3/charge-points"
URL_SERVICE_CARDS = f"{MOBILE_API}cards/service-card"
# Card list with the full card numbers (same backend the app's wallet uses).
URL_CARD_NUMBERS = f"{GATEWAY}mobile-pace/service-cards/v2"
# Charging transactions of the user's cards ("Alle Transaktionen" in the
# app): public charging (ROAD), at home (HOME) and at work (WORK).
EV_WALLET_API = f"{GATEWAY}emobility/ev-wallet/mobile/api/"
URL_CHARGE_SESSIONS = f"{EV_WALLET_API}ev-charge-sessions/get-by-assigned-cards"
EMOBILITY_CONTEXTS = ("HOME", "ROAD", "WORK")
TRANSACTIONS_DAYS = 400  # covers this year and last month
TRANSACTIONS_PAGE_SIZE = 50
TRANSACTIONS_MAX_PAGES = 20
# Web cockpit backends (my.dkv-mobility.com, "Erstattung Heimladen" = HSRE).
URL_CUSTOMER_CURRENT = f"{GATEWAY}customer-search-service/customers/current"
HSRE_BFF = f"{GATEWAY}bff-hsre/"
URL_HSRE_OVERVIEW = f"{HSRE_BFF}v3/hsre-overview"
URL_HSRE_STATION_CONTRACTS = f"{HSRE_BFF}v3/hsre-overview/station-contracts"
URL_HSRE_SETTINGS = f"{HSRE_BFF}customer/hsre-settings"
URL_SESSIONS_EXPORT = f"{HSRE_BFF}reports/charging-sessions/export"

CONF_REFRESH_TOKEN = "refresh_token"
CONF_COCKPIT_TOKEN = "cockpit_refresh_token"
CONF_USERNAME = "username"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_HISTORY_INTERVAL = "history_interval"
CONF_DISTANCE_KM = "distance_km"
CONF_DASHBOARD = "dashboard"
DEFAULT_DISTANCE_KM = 50

DEFAULT_SCAN_INTERVAL = 120  # seconds, live status of the wallbox
DEFAULT_HISTORY_INTERVAL = 30  # minutes, charging sessions export
MIN_SCAN_INTERVAL = 30

USER_AGENT = "HomeAssistant-DKV-eCharge"

# Windows login helper (links shown in the login dialog)
PROJECT_URL = "https://github.com/flame4ever/homeassistant-dkvecharge-Integration"
HELPER_URL = f"{PROJECT_URL}/raw/main/tools/windows/dkv-anmelde-helfer.zip"
HELPER_GUIDE_URL = f"{PROJECT_URL}/blob/main/tools/windows/README.md"
