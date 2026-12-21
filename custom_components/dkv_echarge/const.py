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
CLIENT_ID = "dkv-app"
REDIRECT_URI = "com.dkv-mobility.app://oauth2redirect"
SCOPE = "openid email profile offline_access"

GATEWAY = "https://my.dkv-mobility.com/apidnext/"
# Mobile app backend (DKV@Home wallbox).
MOBILE_API = f"{GATEWAY}emobility/at-home/mobile/api/"
URL_CHARGE_POINTS = f"{MOBILE_API}overview/v3/charge-points"
URL_SERVICE_CARDS = f"{MOBILE_API}cards/service-card"
# Web cockpit backends (my.dkv-mobility.com, "Erstattung Heimladen" = HSRE).
URL_CUSTOMER_CURRENT = f"{GATEWAY}customer-search-service/customers/current"
HSRE_BFF = f"{GATEWAY}bff-hsre/"
URL_HSRE_OVERVIEW = f"{HSRE_BFF}v3/hsre-overview"
URL_HSRE_STATION_CONTRACTS = f"{HSRE_BFF}v3/hsre-overview/station-contracts"
URL_HSRE_SETTINGS = f"{HSRE_BFF}customer/hsre-settings"
URL_SESSIONS_EXPORT = f"{HSRE_BFF}reports/charging-sessions/export"

CONF_REFRESH_TOKEN = "refresh_token"
CONF_USERNAME = "username"
CONF_SCAN_INTERVAL = "scan_interval"
CONF_HISTORY_INTERVAL = "history_interval"

DEFAULT_SCAN_INTERVAL = 120  # seconds, live status of the wallbox
DEFAULT_HISTORY_INTERVAL = 30  # minutes, charging sessions export
MIN_SCAN_INTERVAL = 30

USER_AGENT = "HomeAssistant-DKV-eCharge"
