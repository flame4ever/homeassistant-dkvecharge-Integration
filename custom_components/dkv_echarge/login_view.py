"""Return path of the DKV login to Home Assistant ("like the app").

DKV only allows its app address com.dkv-mobility.app://oauth2redirect as
return address. The small Windows helper (tools/windows in the repository)
registers that address on the PC and forwards it to this view. The login
link's state carries the Home Assistant address and a random part that
belongs to exactly one open setup dialog.
"""

from __future__ import annotations

import base64
import html
import secrets

from aiohttp import web

from homeassistant.components.http import KEY_HASS, HomeAssistantView
from homeassistant.core import HomeAssistant

from .const import DOMAIN

LOGIN_PATH = "/api/dkv_echarge/login"
PENDING = f"{DOMAIN}_pending_logins"
VIEW_REGISTERED = f"{DOMAIN}_login_view"


def make_state(base_url: str) -> str:
    encoded = base64.urlsafe_b64encode(base_url.rstrip("/").encode()).decode().rstrip("=")
    return f"ha1.{encoded}.{secrets.token_urlsafe(16)}"


def ensure_view(hass: HomeAssistant) -> None:
    if not hass.data.get(VIEW_REGISTERED) and getattr(hass, "http", None):
        hass.http.register_view(DkvLoginView())
        hass.data[VIEW_REGISTERED] = True


def register(hass: HomeAssistant, state: str, flow_id: str) -> None:
    ensure_view(hass)
    hass.data.setdefault(PENDING, {})[state] = flow_id


def forget(hass: HomeAssistant, flow_id: str) -> None:
    pending = hass.data.get(PENDING) or {}
    for state in [s for s, f in pending.items() if f == flow_id]:
        pending.pop(state, None)


def _page(title: str, text: str, ok: bool) -> web.Response:
    color = "#43a047" if ok else "#e53935"
    body = (
        "<!doctype html><html lang='de'><head><meta charset='utf-8'>"
        "<meta name='viewport' content='width=device-width,initial-scale=1'>"
        f"<title>{html.escape(title)}</title></head>"
        "<body style='font-family:sans-serif;background:#111;color:#eee;"
        "display:flex;align-items:center;justify-content:center;height:100vh;margin:0'>"
        f"<div style='max-width:32em;text-align:center'><h1 style='color:{color}'>"
        f"{html.escape(title)}</h1><p>{html.escape(text)}</p></div></body></html>"
    )
    return web.Response(text=body, content_type="text/html")


class DkvLoginView(HomeAssistantView):
    """Receives code and state after the DKV login."""

    url = LOGIN_PATH
    name = "api:dkv_echarge:login"
    requires_auth = False  # the browser has no HA token; checked via state

    async def get(self, request: web.Request) -> web.Response:
        hass: HomeAssistant = request.app[KEY_HASS]
        state = request.query.get("state", "")
        code = request.query.get("code", "")
        flow_id = (hass.data.get(PENDING) or {}).pop(state, None)
        if not flow_id or not code:
            return _page(
                "Anmeldung nicht zugeordnet",
                "Zu dieser Anmeldung ist in Home Assistant kein Dialog offen. "
                "Starte die Einrichtung von DKV eCharge bitte neu.",
                False,
            )
        try:
            await hass.config_entries.flow.async_configure(
                flow_id=flow_id, user_input={"code": code}
            )
        except Exception:  # noqa: BLE001 - shown to the user, details in the dialog
            return _page(
                "Anmeldung fehlgeschlagen",
                "Bitte im Home-Assistant-Fenster nachsehen.",
                False,
            )
        return _page(
            "Anmeldung erfolgreich",
            "Du kannst dieses Fenster schließen und zu Home Assistant zurückkehren.",
            True,
        )
