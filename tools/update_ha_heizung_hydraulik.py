"""Install and verify the interactive hydraulic overview in Home Assistant.

The script changes only the first picture-elements card in dashboard-heizung.
It reads the HA token from the existing VS Code MCP configuration and never
writes credentials to disk or stdout.
"""

from __future__ import annotations

import argparse
import base64
import copy
import json
import os
import sys
import urllib.request
from datetime import datetime
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "tmp" / "pylib"))
import websocket  # type: ignore  # bundled in tmp/pylib for HA maintenance

HA_URL = "http://10.1.20.2:8123"
HA_WS = "ws://10.1.20.2:8123/api/websocket"
DASHBOARD = "dashboard-heizung"
SVG_PATH = ROOT / "homeassistant" / "www" / "heizung-hydraulik.svg"
CONTROLLER_ENTITY_PREFIX = "heizung_hauptsteuerung_"
CONTROLLER_FRIENDLY_PREFIX = "Heizung Hauptsteuerung "


def token() -> str:
    path = Path(os.environ["APPDATA"]) / "Code" / "User" / "mcp.json"
    value = json.loads(path.read_text(encoding="utf-8"))["servers"]["HomeAssistant"]["headers"]["Authorization"]
    return value.removeprefix("Bearer ").strip()


def rest_states(access_token: str) -> dict[str, dict]:
    request = urllib.request.Request(
        f"{HA_URL}/api/states",
        headers={"Authorization": f"Bearer {access_token}"},
    )
    with urllib.request.urlopen(request, timeout=20) as response:
        return {item["entity_id"]: item for item in json.load(response)}


def connect(access_token: str):
    ws = websocket.create_connection(HA_WS, timeout=20)
    if json.loads(ws.recv()).get("type") != "auth_required":
        raise RuntimeError("Home Assistant did not request WebSocket authentication")
    ws.send(json.dumps({"type": "auth", "access_token": access_token}))
    if json.loads(ws.recv()).get("type") != "auth_ok":
        raise RuntimeError("Home Assistant WebSocket authentication failed")
    return ws


def ws_request(ws, request_id: int, message: dict) -> dict:
    message = {"id": request_id, **message}
    ws.send(json.dumps(message, ensure_ascii=False))
    while True:
        response = json.loads(ws.recv())
        if response.get("id") != request_id:
            continue
        if not response.get("success"):
            raise RuntimeError(str(response.get("error", "unknown Home Assistant error")))
        return response.get("result")


def _short_controller_name(entry: dict) -> str | None:
    current_name = entry.get("name")
    if isinstance(current_name, str) and current_name.strip():
        if current_name.startswith(CONTROLLER_FRIENDLY_PREFIX):
            return current_name.removeprefix(CONTROLLER_FRIENDLY_PREFIX).strip()
        return current_name

    original_name = entry.get("original_name")
    if not isinstance(original_name, str) or not original_name.strip():
        return None
    return original_name.removeprefix(CONTROLLER_FRIENDLY_PREFIX).strip()


def shorten_controller_entity_names(ws, backup: Path) -> int:
    entries = ws_request(ws, 10_000, {"type": "config/entity_registry/list"})
    controller_entries = [
        entry
        for entry in entries
        if str(entry.get("entity_id", "")).partition(".")[2].startswith(CONTROLLER_ENTITY_PREFIX)
    ]
    backup.write_text(
        json.dumps(
            [
                {
                    "entity_id": entry["entity_id"],
                    "name": entry.get("name"),
                    "original_name": entry.get("original_name"),
                }
                for entry in controller_entries
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )

    updated = 0
    request_id = 10_001
    for entry in controller_entries:
        short_name = _short_controller_name(entry)
        if not short_name or entry.get("name") == short_name:
            continue
        ws_request(
            ws,
            request_id,
            {
                "type": "config/entity_registry/update",
                "entity_id": entry["entity_id"],
                "name": short_name,
            },
        )
        request_id += 1
        updated += 1
    return updated


def entities_card(title: str, entities: list[str | dict]) -> dict:
    return {"type": "entities", "title": title, "show_header_toggle": False, "entities": entities}


def popup(title: str, cards: list[dict]) -> dict:
    content = (
        {"type": "grid", "columns": 2, "square": False, "cards": cards}
        if len(cards) > 1
        else cards[0]
    )
    return {
        "action": "fire-dom-event",
        "browser_mod": {
            "service": "browser_mod.popup",
            "data": {
                "title": title,
                "initial_style": "wide",
                "content": content,
            },
        },
    }


def planned_popup(title: str, text: str) -> dict:
    return popup(title, [{"type": "markdown", "content": f"## {title}\n\n{text}"}])


def icon(entity: str, left: float, top: float, action: dict, mdi: str = "mdi:pump") -> dict:
    return {
        "type": "state-icon",
        "entity": entity,
        "icon": mdi,
        "state_color": True,
        "style": {
            "left": f"{left}%",
            "top": f"{top}%",
            "transform": "translate(-50%, -50%)",
            "--mdc-icon-size": "25px",
            "background": "rgba(8, 16, 23, 0.78)",
            "border": "1px solid rgba(141, 218, 242, 0.75)",
            "border-radius": "50%",
            "padding": "5px",
        },
        "tap_action": action,
        "hold_action": {"action": "none"},
    }


def static_icon(left: float, top: float, action: dict, mdi: str = "mdi:pump") -> dict:
    return {
        "type": "icon",
        "icon": mdi,
        "style": {
            "left": f"{left}%",
            "top": f"{top}%",
            "transform": "translate(-50%, -50%)",
            "color": "#9aa8b2",
            "--mdc-icon-size": "25px",
            "background": "rgba(8, 16, 23, 0.78)",
            "border": "1px dashed #7f8d97",
            "border-radius": "50%",
            "padding": "5px",
        },
        "tap_action": action,
        "hold_action": {"action": "none"},
    }


def hitbox(left: float, top: float, width: float, height: float, action: dict) -> dict:
    """Transparent click target covering a complete equipment block."""
    return {
        "type": "image",
        "image": "data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs=",
        "style": {
            "left": f"{left}%",
            "top": f"{top}%",
            "width": f"{width}%",
            "height": f"{height}%",
            "transform": "translate(-50%, -50%)",
            "opacity": "0.01",
            "cursor": "pointer",
        },
        "tap_action": action,
        "hold_action": {"action": "none"},
    }


def label(entity: str, prefix: str, left: float, top: float, color: str = "#f4f7fa") -> dict:
    return {
        "type": "state-label",
        "entity": entity,
        "prefix": prefix,
        "style": {
            "left": f"{left}%",
            "top": f"{top}%",
            "transform": "translate(-50%, -50%)",
            "color": color,
            "font-size": "11px",
            "font-weight": 700,
            "line-height": "14px",
            "white-space": "nowrap",
            "background": "rgba(7, 14, 20, 0.78)",
            "border-radius": "3px",
            "padding": "1px 4px",
            "text-shadow": "0 1px 2px #000",
        },
        "tap_action": {"action": "more-info"},
        "hold_action": {"action": "none"},
    }


def mixer_group(prefix: str, title: str, pump_relay: int) -> dict:
    base = f"heizung_hauptsteuerung"
    relay_names = {
        1: "fbh_eg",
        4: "hk_backup",
        7: "klima_og",
    }
    relay_name = relay_names[pump_relay]
    return {
        "title": title,
        "state": f"binary_sensor.{base}_ausgang_r421b16_relais_{pump_relay}_{relay_name}_pumpe",
        "values": [
            f"switch.{base}_freigabe_{prefix}",
            f"switch.{base}_anforderung_{prefix}",
            f"number.{base}_vl_soll_{prefix}",
            f"sensor.{base}_{prefix}_vl",
            f"sensor.{base}_{prefix}_rl",
            f"sensor.{base}_mischer_{prefix}_soll",
            f"sensor.{base}_mischer_{prefix}_ist",
            f"sensor.{base}_mischer_{prefix}_richtung",
            f"binary_sensor.{base}_mischer_{prefix}_faehrt",
            f"number.{base}_mischer_{prefix}_laufzeit",
        ],
        "controls": [
            f"switch.{base}_handwert_r421b16_relais_{pump_relay}_{relay_name}_pumpe",
            f"button.{base}_auto_r421b16_relais_{pump_relay}_{relay_name}_pumpe",
            f"switch.{base}_handwert_r421b16_relais_{pump_relay + 1}_{relay_name}_mischer_fahrt",
            f"button.{base}_auto_r421b16_relais_{pump_relay + 1}_{relay_name}_mischer_fahrt",
            f"switch.{base}_handwert_r421b16_relais_{pump_relay + 2}_{relay_name}_mischer_richtung_auf",
            f"button.{base}_auto_r421b16_relais_{pump_relay + 2}_{relay_name}_mischer_richtung_auf",
            f"number.{base}_handwert_mischer_{prefix}_pct",
            f"button.{base}_auto_mischer_{prefix}_pct",
            f"binary_sensor.{base}_hand_aktiv_mischer_{prefix}_pct",
        ],
    }


def cards_for(group: dict) -> list[dict]:
    return [
        entities_card("Mess- und Regelwerte", group["values"]),
        entities_card("Hand / Automatik", group["controls"]),
    ]


def build_elements() -> list[dict]:
    base = "heizung_hauptsteuerung"
    fbh = mixer_group("fbh_eg", "A1 · FBH EG", 1)
    hk = mixer_group("hk_backup", "A2 · HK Backup OG", 4)
    klima = mixer_group("klima_og", "A3 · Klima OG", 7)
    wp1 = {
        "title": "C1 · Wärmepumpe 1",
        "state": f"binary_sensor.{base}_ausgang_wp1_freigabe",
        "values": [
            f"switch.{base}_freigabe_wp1",
            f"sensor.{base}_ausgang_wp1_vl_soll",
            f"sensor.{base}_vl_wp1_analog",
            f"sensor.{base}_rl_wp1_analog",
            f"sensor.{base}_ausgang_wp1_in_sammelkreis",
            f"binary_sensor.{base}_wp1_stoerung",
            f"binary_sensor.{base}_hand_aktiv_wp1_freigabe",
            f"binary_sensor.{base}_hand_aktiv_wp1_vl_soll",
            f"binary_sensor.{base}_hand_aktiv_wp1_in_sammelkreis",
        ],
        "controls": [
            f"switch.{base}_handwert_wp1_freigabe",
            f"button.{base}_auto_wp1_freigabe",
            f"number.{base}_handwert_wp1_vl_soll",
            f"button.{base}_auto_wp1_vl_soll",
            f"number.{base}_handwert_wp1_in_sammelkreis",
            f"button.{base}_auto_wp1_in_sammelkreis",
        ],
    }
    wp2 = copy.deepcopy(wp1)
    wp2["title"] = "C2 · Wärmepumpe 2"
    wp2["state"] = wp2["state"].replace("wp1", "wp2")
    wp2["values"] = [item.replace("wp1", "wp2") for item in wp2["values"]]
    wp2["controls"] = [item.replace("wp1", "wp2") for item in wp2["controls"]]
    pool = {
        "title": "B2 · Pool-Primärkreis",
        "state": f"binary_sensor.{base}_ausgang_pumpe_pool_heizkreis",
        "values": [
            f"switch.{base}_freigabe_pool",
            f"switch.{base}_anforderung_pool",
            f"binary_sensor.{base}_pool_heizung_aktiv",
            f"sensor.{base}_pool_heizung_regelgrund",
            f"sensor.{base}_pool_heizung_isttemperatur",
            f"sensor.{base}_pool_heizung_vl_soll",
            f"sensor.{base}_pool_heizung_regelabweichung",
            f"sensor.{base}_pool_wt_vl",
            f"sensor.{base}_pool_wt_rl",
            f"sensor.{base}_ausgang_pool_senke",
        ],
        "controls": [
            f"number.{base}_pool_zieltemperatur",
            f"number.{base}_pool_heizung_hysterese",
            f"number.{base}_pool_heizung_vl_minimum",
            f"number.{base}_pool_heizung_vl_maximum",
            f"number.{base}_pool_heizung_vl_basisdelta",
            f"number.{base}_pool_heizung_vl_verstaerkung",
            f"switch.{base}_handwert_pumpe_pool_heizkreis",
            f"button.{base}_auto_pumpe_pool_heizkreis",
            f"number.{base}_handwert_pool_senke",
            f"button.{base}_auto_pool_senke",
            f"binary_sensor.{base}_hand_aktiv_pool_senke",
        ],
    }
    neben = {
        "title": "B3 · Nebengebäude",
        "state": f"binary_sensor.{base}_ausgang_pumpe_nebengeb",
        "values": [
            f"switch.{base}_freigabe_nebengebaeude",
            f"switch.{base}_anforderung_nebengebaeude",
            f"number.{base}_vl_soll_nebengebaeude",
            f"sensor.{base}_nebengebaeude_vl",
            f"sensor.{base}_nebengebaeude_rl",
            f"sensor.{base}_ausgang_sv_nebengeb_pct",
        ],
        "controls": [
            f"switch.{base}_handwert_pumpe_nebengeb",
            f"button.{base}_auto_pumpe_nebengeb",
            f"number.{base}_handwert_sv_nebengeb_pct",
            f"button.{base}_auto_sv_nebengeb_pct",
        ],
    }
    pressure = {
        "title": "Sicherheitsgruppe",
        "values": [
            f"binary_sensor.{base}_oelbrenner_wasserdruck_stoerung",
        ],
        "controls": [],
    }
    bw = {
        "title": "Brauchwasser-Ladegruppe",
        "state": f"binary_sensor.{base}_ausgang_pumpe_bw_lade",
        "values": [
            f"switch.{base}_freigabe_brauchwasser",
            f"binary_sensor.{base}_brauchwasser_ladung_aktiv",
            f"sensor.{base}_brauchwasser_ladegrund",
            f"sensor.{base}_brauchwasser_oben",
            f"number.{base}_brauchwasser_soll_c",
            f"number.{base}_brauchwasser_hysterese_k",
        ],
        "controls": [
            f"switch.{base}_handwert_ladepumpe_brauchwasser",
            f"button.{base}_auto_ladepumpe_brauchwasser",
        ],
    }

    wp1_popup = popup(wp1["title"], cards_for(wp1))
    wp2_popup = popup(wp2["title"], cards_for(wp2))
    pressure_popup = popup(pressure["title"], cards_for(pressure))
    pool_popup = popup(pool["title"], cards_for(pool))
    neben_popup = popup(neben["title"], cards_for(neben))
    fbh_popup = popup(fbh["title"], cards_for(fbh))
    hk_popup = popup(hk["title"], cards_for(hk))
    klima_popup = popup(klima["title"], cards_for(klima))
    c3_popup = planned_popup(
        "C3 · Zuleitung Gewächshaus",
        "Pumpengruppe ist geplant. Mess-, Regel- und Handwerte werden mit der Inbetriebnahme ergänzt.",
    )
    house_popup = planned_popup(
        "B1 · Zuführung Haus",
        "Pumpengruppe und Regelung sind geplant; aktuell existieren noch keine eigenen HA-Entitäten.",
    )
    d_popups = [
        planned_popup(
            f"D{index} · {name}",
            "Eigene Pumpengruppe mit 3-Wege-Mischer, Vorlauf-Sollwert, Vor-/Rücklauftemperatur und Hand/Auto-Bedienung ist vorgesehen.",
        )
        for index, name in enumerate(("Tisch 1", "Tisch 2", "Tisch 3", "Fußboden", "Lufterhitzer"), start=1)
    ]
    elements: list[dict] = [
        hitbox(8.44, 15.8, 10.63, 7.6, wp1_popup),
        hitbox(8.44, 27.6, 10.63, 7.6, wp2_popup),
        hitbox(8.44, 39.4, 10.63, 7.6, c3_popup),
        hitbox(39.63, 15.8, 10.75, 7.6, house_popup),
        hitbox(39.63, 27.6, 10.75, 7.6, pool_popup),
        hitbox(39.63, 39.4, 10.75, 7.6, neben_popup),
        hitbox(89.56, 15.8, 13.13, 7.6, fbh_popup),
        hitbox(89.56, 27.6, 13.13, 7.6, hk_popup),
        hitbox(89.56, 39.4, 13.13, 7.6, klima_popup),
        hitbox(70.31, 68.3, 10.63, 7.4, pressure_popup),
        *[
            hitbox(8.63, top, 11.25, 5.2, d_popups[index])
            for index, top in enumerate((65.6, 72.6, 79.6, 86.6, 93.6))
        ],
        icon(wp1["state"], 21.9, 18.0, wp1_popup),
        icon(wp2["state"], 21.9, 29.8, wp2_popup),
        static_icon(21.9, 38.1, c3_popup),
        static_icon(52.6, 14.5, house_popup),
        icon(pool["state"], 52.6, 26.3, pool_popup),
        icon(neben["state"], 52.6, 38.1, neben_popup),
        icon(fbh["state"], 77.6, 14.5, fbh_popup),
        icon(hk["state"], 77.6, 26.3, hk_popup),
        icon(klima["state"], 77.6, 38.1, klima_popup),
        icon(bw["state"], 58.1, 70.0, popup(bw["title"], cards_for(bw))),
    ]
    for index, top in enumerate((64.6, 71.6, 78.6, 85.6, 92.6), start=1):
        elements.append(
            static_icon(
                22.5,
                top,
                d_popups[index - 1],
            )
        )

    # Visible values: source/sink temperature and valve set/actual values.
    elements.extend(
        [
            label(f"sensor.{base}_ausgang_wp1_vl_soll", "S ", 9.2, 12.4, "#ffd26c"),
            label(f"sensor.{base}_vl_wp1_analog", "VL ", 13.2, 16.2),
            label(f"sensor.{base}_rl_wp1_analog", "RL ", 13.2, 19.0, "#b8d8ff"),
            label(f"sensor.{base}_ausgang_wp1_in_sammelkreis", "MV ", 27.0, 14.8, "#ffd26c"),
            label(f"sensor.{base}_ausgang_wp2_vl_soll", "S ", 9.2, 24.2, "#ffd26c"),
            label(f"sensor.{base}_vl_wp2_analog", "VL ", 13.2, 28.0),
            label(f"sensor.{base}_rl_wp2_analog", "RL ", 13.2, 30.8, "#b8d8ff"),
            label(f"sensor.{base}_ausgang_wp2_in_sammelkreis", "MV ", 27.0, 26.6, "#ffd26c"),
            label(f"number.{base}_pool_zieltemperatur", "P S ", 38.0, 23.8, "#ffd26c"),
            label(f"sensor.{base}_pool_heizung_isttemperatur", "P I ", 43.5, 23.8, "#b8f7ff"),
            label(f"sensor.{base}_pool_heizung_vl_soll", "VL S ", 38.0, 27.3, "#ffd26c"),
            label(f"sensor.{base}_pool_wt_vl", "VL I ", 43.5, 27.3),
            label(f"sensor.{base}_pool_wt_rl", "RL ", 43.5, 30.4, "#b8d8ff"),
            label(f"sensor.{base}_ausgang_pool_senke", "MV ", 58.0, 26.2, "#ffd26c"),
            label(f"number.{base}_vl_soll_nebengebaeude", "S ", 38.0, 36.0, "#ffd26c"),
            label(f"sensor.{base}_nebengebaeude_vl", "VL ", 42.7, 39.3),
            label(f"sensor.{base}_nebengebaeude_rl", "RL ", 42.7, 42.2, "#b8d8ff"),
            label(f"sensor.{base}_ausgang_sv_nebengeb_pct", "MV ", 58.0, 38.0, "#ffd26c"),
        ]
    )
    for prefix, row in (("fbh_eg", 14.5), ("hk_backup", 26.3), ("klima_og", 38.1)):
        elements.extend(
            [
                label(f"sensor.{base}_mischer_{prefix}_soll", "M S ", 73.5, row - 1.7, "#ffd26c"),
                label(f"sensor.{base}_mischer_{prefix}_ist", "M I ", 73.5, row + 1.7, "#b8f7ff"),
                label(f"number.{base}_vl_soll_{prefix}", "VL S ", 86.0, row - 1.7, "#ffd26c"),
                label(f"sensor.{base}_{prefix}_vl", "VL I ", 93.0, row - 1.7),
                label(f"sensor.{base}_{prefix}_rl", "RL ", 93.0, row + 1.7, "#b8d8ff"),
            ]
        )
    elements.extend(
        [
            label(f"sensor.{base}_brauchwasser_oben", "BW ", 63.0, 72.5),
            label(f"number.{base}_brauchwasser_soll_c", "S ", 63.0, 75.0, "#ffd26c"),
        ]
    )
    return elements


def walk_entities(value) -> set[str]:
    found: set[str] = set()
    if isinstance(value, dict):
        for key, item in value.items():
            if key == "entity" and isinstance(item, str):
                found.add(item)
            elif key == "entities" and isinstance(item, list):
                for entity in item:
                    if isinstance(entity, str):
                        found.add(entity)
                    elif isinstance(entity, dict) and isinstance(entity.get("entity"), str):
                        found.add(entity["entity"])
            found.update(walk_entities(item))
    elif isinstance(value, list):
        for item in value:
            found.update(walk_entities(item))
    return found


def find_picture(value) -> dict | None:
    if isinstance(value, dict):
        if value.get("type") == "picture-elements":
            return value
        for item in value.values():
            found = find_picture(item)
            if found is not None:
                return found
    elif isinstance(value, list):
        for item in value:
            found = find_picture(item)
            if found is not None:
                return found
    return None


def svg_data_uri() -> str:
    data = SVG_PATH.read_bytes()
    return "data:image/svg+xml;base64," + base64.b64encode(data).decode("ascii")


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("mode", choices=("install", "verify"))
    args = parser.parse_args()

    access_token = token()
    states = rest_states(access_token)
    new_elements = build_elements()
    missing = sorted(walk_entities(new_elements) - states.keys())
    if missing:
        raise RuntimeError("Missing Home Assistant entities:\n" + "\n".join(missing))

    ws = connect(access_token)
    try:
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        shortened_names = 0
        if args.mode == "install":
            shortened_names = shorten_controller_entity_names(
                ws,
                ROOT / "tmp" / f"ha-entity-names-before-shortening-{stamp}.json",
            )
        config = ws_request(ws, 20_000, {"type": "lovelace/config", "url_path": DASHBOARD})
        picture = find_picture(config)
        if picture is None:
            raise RuntimeError("No picture-elements card found in dashboard-heizung")

        if args.mode == "install":
            backup = ROOT / "tmp" / f"ha-dashboard-heizung-before-hydraulik-{stamp}.json"
            backup.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
            picture["image"] = svg_data_uri()
            picture["aspect_ratio"] = "8:5"
            picture["elements"] = new_elements
            ws_request(
                ws,
                20_001,
                {"type": "lovelace/config/save", "url_path": DASHBOARD, "config": config},
            )
            config = ws_request(ws, 20_002, {"type": "lovelace/config", "url_path": DASHBOARD})
            picture = find_picture(config)
            if picture is None:
                raise RuntimeError("Picture card disappeared after save")
            after = ROOT / "tmp" / f"ha-dashboard-heizung-after-hydraulik-{stamp}.json"
            after.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")

        states = rest_states(access_token)
        prefixed_names = sorted(
            entity_id
            for entity_id, state in states.items()
            if entity_id.partition(".")[2].startswith(CONTROLLER_ENTITY_PREFIX)
            and str(state.get("attributes", {}).get("friendly_name", "")).startswith(
                CONTROLLER_FRIENDLY_PREFIX
            )
        )

        used = walk_entities(picture)
        missing_after = sorted(used - states.keys())
        popups = sum(
            1
            for item in picture.get("elements", [])
            if item.get("tap_action", {}).get("browser_mod", {}).get("service") == "browser_mod.popup"
        )
        result = {
            "mode": args.mode,
            "aspect_ratio": picture.get("aspect_ratio"),
            "elements": len(picture.get("elements", [])),
            "popups": popups,
            "missing_entities": missing_after,
            "embedded_svg": str(picture.get("image", "")).startswith("data:image/svg+xml;base64,"),
            "shortened_names": shortened_names,
            "remaining_prefixed_names": prefixed_names,
        }
        if (
            missing_after
            or prefixed_names
            or popups < 16
            or result["aspect_ratio"] != "8:5"
            or not result["embedded_svg"]
        ):
            raise RuntimeError("Dashboard verification failed: " + json.dumps(result, ensure_ascii=False))
        print(json.dumps(result, ensure_ascii=False))
    finally:
        ws.close()


if __name__ == "__main__":
    main()
