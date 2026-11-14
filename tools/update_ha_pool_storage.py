"""Add pool-storage controls without replacing the existing hydraulic drawing."""

import argparse
import copy
import json
from datetime import datetime

import update_ha_heizung_hydraulik as ha


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--url", default="http://10.1.20.2:8123")
    args = parser.parse_args()
    ha.HA_URL = args.url
    ha.HA_WS = args.url.replace("http", "ws", 1) + "/api/websocket"
    token = ha.token()
    ws = ha.connect(token)
    try:
        registry = ha.ws_request(ws, 1, {"type": "config/entity_registry/list"})
        lookup = {x["unique_id"]: x["entity_id"] for x in registry if x.get("platform") == "mqtt"}
        def row(key, name):
            return {"entity": lookup["heizung_hauptsteuerung_" + key], "name": name}

        card = {"type": "entities", "title": "Poolheizung · Speicher", "show_header_toggle": False,
            "entities": [
                row("pool_speicher_modus", "Regelung"),
                {"entity": "binary_sensor.heizung_hauptsteuerung_brauchwasser_ladung_aktiv", "name": "Heizanforderung"},
                {"entity": "sensor.heizung_hauptsteuerung_brauchwasser_ladegrund", "name": "Schaltgrund"},
                row("pool_zieltemperatur_c", "Pool-Zieltemperatur"),
                row("pool_speicher_pool_ist", "Pooltemperatur Ist"),
                row("pool_speicher_soll", "Speicher-Soll wirksam"),
                {"entity": "sensor.heizung_hauptsteuerung_bw_oben", "name": "Speichertemperatur Ist"},
                row("pool_speicher_max_c", "Speicher-Soll maximal"),
                row("pool_speicher_verstaerkung", "Verstärkung"),
                row("brauchwasser_soll_c", "Speicher-Soll Hand"),
                row("brauchwasser_kessel_reserve_k", "Kesselreserve"),
                row("pool_speicher_grund", "Regelgrund"),
            ]}
        states = ha.rest_states(token)
        missing = ha.walk_entities(card) - states.keys()
        if missing:
            raise RuntimeError(f"Missing entities: {sorted(missing)}")
        config = ha.ws_request(ws, 2, {"type": "lovelace/config", "url_path": ha.DASHBOARD})
        stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
        backup = ha.ROOT / "tmp" / f"ha-pool-storage-before-{stamp}.json"
        backup.write_text(json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8")
        view = next(v for v in config["views"] if v.get("path") == "heizung")
        sections = view["sections"]
        section = next((s for s in sections if any(c.get("title") == card["title"]
                       for c in s.get("cards", []))), None)
        if section is None:
            sections.insert(1, {"type": "grid", "cards": [copy.deepcopy(card)]})
        else:
            section["cards"] = [copy.deepcopy(card) if c.get("title") == card["title"] else c
                                for c in section["cards"]]
        picture = ha.find_picture(config)
        changed = 0
        for element in picture.get("elements", []):
            data = element.get("tap_action", {}).get("browser_mod", {}).get("data", {})
            title = data.get("title", "")
            if title.startswith("B2") or title in {"Brauchwasser-Ladegruppe", "Poolheizung · Bestandsspeicher"}:
                content = data["content"]
                if not (content.get("type") == "vertical-stack" and
                        content.get("cards", [{}])[0].get("title") == card["title"]):
                    data["content"] = {"type": "vertical-stack", "cards": [copy.deepcopy(card), content]}
                else:
                    content["cards"][0] = copy.deepcopy(card)
                if title == "Brauchwasser-Ladegruppe":
                    data["title"] = "Poolheizung · Bestandsspeicher"
                changed += 1
        ha.ws_request(ws, 3, {"type": "lovelace/config/save", "url_path": ha.DASHBOARD, "config": config})
        verified = ha.ws_request(ws, 4, {"type": "lovelace/config", "url_path": ha.DASHBOARD})
        if verified != config:
            raise RuntimeError("Dashboard readback differs")
        (ha.ROOT / "tmp" / "ha-pool-storage-card.json").write_text(
            json.dumps(card, ensure_ascii=False, indent=2), encoding="utf-8")
        print(json.dumps({"url": args.url + "/dashboard-heizung/heizung", "popups": changed,
                          "entities": ha.walk_entities(card).__len__(), "readback": "ok"}))
    finally:
        ws.close()


if __name__ == "__main__":
    main()
