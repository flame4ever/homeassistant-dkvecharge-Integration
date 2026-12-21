"""Ready-made dashboard "DKV eCharge" in the sidebar.

The integration registers a read-only (YAML mode) Lovelace dashboard whose
cards point at this installation's entities, looked up by unique_id, so it
works regardless of language or renamed entities. To customise it, open the
raw configuration editor, copy everything into a dashboard of your own and
switch this one off in the options.
"""

from __future__ import annotations

import logging
from typing import Any

from homeassistant.components import frontend
from homeassistant.config_entries import ConfigEntry
from homeassistant.core import HomeAssistant
from homeassistant.helpers import entity_registry as er
from homeassistant.helpers.json import json_bytes, json_fragment

from .const import DOMAIN

try:  # internal Lovelace API, may change between Home Assistant versions
    from homeassistant.components.lovelace.const import LOVELACE_DATA
    from homeassistant.components.lovelace.dashboard import LovelaceConfig
except ImportError:  # pragma: no cover
    LOVELACE_DATA = None
    LovelaceConfig = object  # type: ignore[assignment,misc]

_LOGGER = logging.getLogger(__name__)

URL_PATH = "dkv-echarge"
TITLE = "DKV eCharge"
ICON = "mdi:ev-station"

MONTHS = "['Jan','Feb','Mär','Apr','Mai','Jun','Jul','Aug','Sep','Okt','Nov','Dez']"


def _monthly_table(entity: str, color: str) -> str:
    return (
        f"{{% set mn = {MONTHS} -%}}\n"
        f"{{% set all = state_attr('{entity}', 'monthly') or [] -%}}\n"
        "{% set ns = namespace(on=false, rows=[]) -%}\n"
        "{% for m in all %}{% if m.amount > 0 or m.count > 0 %}{% set ns.on = true %}{% endif %}"
        "{% if ns.on %}{% set ns.rows = ns.rows + [m] %}{% endif %}{% endfor -%}\n"
        "{% set mx = (ns.rows | map(attribute='amount') | max) if ns.rows else 0 -%}\n"
        "{% if not ns.rows %}Noch keine Ladungen.{% else -%}\n"
        "| Monat | Ladungen | kWh | € | |\n|:--|--:|--:|--:|:--|\n"
        "{% for m in ns.rows -%}\n"
        "{% set y, mo = m.month.split('-') -%}\n"
        "| {{ mn[mo|int - 1] }} {{ y }} | {{ m.count }} | "
        "{{ '%.1f' | format(m.energy_kwh) | replace('.', ',') }} | "
        "{{ '%.2f' | format(m.amount) | replace('.', ',') }}&nbsp;€ | "
        f"<font color=\"{color}\">"
        "{{ '█' * ((m.amount / mx * 12) | round(0, 'ceil') | int) if mx > 0 and m.amount > 0 else '' }}"
        "</font> |\n"
        "{% endfor -%}\n"
        "| **Summe** | **{{ ns.rows | sum(attribute='count') }}** | "
        "**{{ '%.1f' | format(ns.rows | sum(attribute='energy_kwh')) | replace('.', ',') }}** | "
        f"**{{{{ '%.2f' | format(states('{entity}') | float(0)) | replace('.', ',') }}}}&nbsp;€** | |\n"
        "{% endif %}"
    )


def build_config(ids: dict[str, str], km: float) -> dict[str, Any]:
    """Lovelace config for the entity ids of one config entry."""
    home_amount = ids["amount_12_months"]
    public_amount = ids["public_amount_12_months"]
    home_n = ids["home_sessions_12_months"]
    near = ids["public_near_12_months"]
    far = ids["public_far_12_months"]
    km_txt = f"{km:g}"
    overview = (
        "{% macro p(e) %}{{ (state_attr(e,'share_percent') | float(0)) | round(0) | int }}&nbsp;%{% endmacro -%}\n"
        f"{{% set h = states('{home_n}') | int(0) -%}}"
        f"{{% set n = states('{near}') | int(0) -%}}"
        f"{{% set f = states('{far}') | int(0) -%}}\n"
        f"| 🏠 Zuhause geladen | 📍 Öffentlich bis {km_txt} km | 🚗 Öffentlich über {km_txt} km |\n"
        "|:-:|:-:|:-:|\n"
        "| <h1>{{ h }}</h1> | <h1>{{ n }}</h1> | <h1>{{ f }}</h1> |\n"
        f"| **{{{{ p('{home_n}') }}}}** | **{{{{ p('{near}') }}}}** | **{{{{ p('{far}') }}}}** |\n\n"
        "<center><small>Ladungen der letzten 12 Monate, zusammen {{ h + n + f }}</small></center>"
    )
    sessions = (
        "| Datum | Ort | Entf. | kWh | Kosten |\n|:--|:--|--:|--:|--:|\n"
        f"{{% set s = (state_attr('{far}','sessions') or []) + (state_attr('{near}','sessions') or []) -%}}\n"
        "{% for x in s | sort(attribute='date', reverse=true) -%}\n"
        "{% set d = x.date.split('-') -%}{% set parts = (x.location or '?').split(', ') -%}\n"
        "| {{ '🚗' if x.kind == 'far' else '🏠' }}&nbsp;{{ d[2] }}.{{ d[1] }}. | "
        "**{{ parts[-1] }}**<br><small>{{ parts[:-1] | join(', ') }}</small> | "
        "{{ (x.distance_km | round(0) | int) if x.distance_km is not none else '?' }}&nbsp;km | "
        "{{ '%.1f' | format(x.energy_kwh or 0) | replace('.', ',') }} | "
        "{{ '%.2f' | format(x.amount or 0) | replace('.', ',') }}&nbsp;€ |\n"
        "{% endfor -%}"
    )
    return {
        "title": TITLE,
        "views": [
            {
                "type": "sections",
                "title": "Übersicht",
                "path": "uebersicht",
                "icon": ICON,
                "max_columns": 3,
                "dense_section_placement": True,
                "sections": [
                    {
                        "type": "grid",
                        "column_span": 1,
                        "cards": [
                            {
                                "type": "tile",
                                "entity": public_amount,
                                "name": "Öffentlich Kosten 12 Monate",
                                "icon": "mdi:ev-station",
                                "color": "red",
                                "grid_options": {"columns": 6},
                            },
                            {
                                "type": "tile",
                                "entity": home_amount,
                                "name": "Erstattung 12 Monate",
                                "icon": "mdi:home-lightning-bolt",
                                "color": "green",
                                "grid_options": {"columns": 6},
                            },
                            {"type": "markdown", "content": overview},
                            {
                                "type": "heading",
                                "heading": "Erstattung zuhause pro Monat",
                                "icon": "mdi:home-lightning-bolt",
                            },
                            {
                                "type": "markdown",
                                "grid_options": {"columns": "full"},
                                "content": _monthly_table(home_amount, "#43a047"),
                            },
                        ],
                    },
                    {
                        "type": "grid",
                        "column_span": 1,
                        "cards": [
                            {
                                "type": "heading",
                                "heading": "Öffentliche Kosten pro Monat",
                                "icon": "mdi:cash",
                            },
                            {
                                "type": "markdown",
                                "grid_options": {"columns": "full"},
                                "content": _monthly_table(public_amount, "#e53935"),
                            },
                        ],
                    },
                    {
                        "type": "grid",
                        "column_span": 1,
                        "cards": [
                            {
                                "type": "heading",
                                "heading": "Öffentliche Ladungen",
                                "icon": "mdi:map-marker-distance",
                            },
                            {
                                "type": "markdown",
                                "grid_options": {"columns": "full"},
                                "content": sessions,
                            },
                        ],
                    },
                ],
            }
        ],
    }


KEYS = (
    "amount_12_months",
    "public_amount_12_months",
    "home_sessions_12_months",
    "public_near_12_months",
    "public_far_12_months",
)


class DkvDashboard(LovelaceConfig):
    """Generated, read-only dashboard."""

    def __init__(self, hass: HomeAssistant, entry: ConfigEntry) -> None:
        super().__init__(
            hass,
            URL_PATH,
            {"id": URL_PATH, "mode": "yaml", "title": TITLE, "icon": ICON},
        )
        self._entry = entry

    @property
    def mode(self) -> str:
        return "yaml"

    def _config(self) -> dict[str, Any]:
        registry = er.async_get(self.hass)
        ids = {}
        for key in KEYS:
            uid = f"{self._entry.unique_id}_{key}"
            ids[key] = registry.async_get_entity_id("sensor", DOMAIN, uid) or f"sensor.{key}"
        km = self._entry.runtime_data.distance_km
        return build_config(ids, km)

    async def async_get_info(self) -> dict[str, Any]:
        return {"mode": "yaml", "views": 1}

    async def async_load(self, force: bool) -> dict[str, Any]:
        return self._config()

    async def async_json(self, force: bool) -> json_fragment:
        return json_fragment(json_bytes(self._config()))


def async_register(hass: HomeAssistant, entry: ConfigEntry) -> bool:
    """Add the dashboard to the sidebar. Returns False if the path is taken."""
    data = hass.data.get(LOVELACE_DATA) if LOVELACE_DATA else None
    if data is None or not hasattr(data, "dashboards"):
        _LOGGER.debug("Lovelace nicht geladen, kein DKV-Dashboard")
        return False
    existing = data.dashboards.get(URL_PATH)
    if existing is not None and not isinstance(existing, DkvDashboard):
        _LOGGER.warning(
            "Es gibt schon ein Dashboard unter /%s. Das DKV-Dashboard der "
            "Integration wird nicht angelegt. Lösche das alte, um es zu nutzen.",
            URL_PATH,
        )
        return False
    data.dashboards[URL_PATH] = DkvDashboard(hass, entry)
    frontend.async_register_built_in_panel(
        hass,
        "lovelace",
        sidebar_title=TITLE,
        sidebar_icon=ICON,
        frontend_url_path=URL_PATH,
        config={"mode": "yaml"},
        require_admin=False,
        update=existing is not None,
    )
    return True


def async_unregister(hass: HomeAssistant) -> None:
    data = hass.data.get(LOVELACE_DATA) if LOVELACE_DATA else None
    if data is not None and isinstance(data.dashboards.get(URL_PATH), DkvDashboard):
        data.dashboards.pop(URL_PATH, None)
        frontend.async_remove_panel(hass, URL_PATH)
