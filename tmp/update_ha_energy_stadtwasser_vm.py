from __future__ import annotations

import json
import os
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "pylib"))
import websocket


VALUE_ENTITY = "sensor.stadtwasser_vm_erkennung_stadtwasser_vm_zahlerstand"
RATE_ENTITY = "sensor.stadtwasser_vm_erkennung_stadtwasser_vm_durchfluss"


def token() -> str:
    path = Path(os.environ["APPDATA"]) / "Code" / "User" / "mcp.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["servers"]["HomeAssistant"]["headers"]["Authorization"].removeprefix(
        "Bearer "
    ).strip()


def request(ws, message: dict) -> dict:
    ws.send(json.dumps(message, ensure_ascii=False))
    while True:
        response = json.loads(ws.recv())
        if response.get("id") == message["id"]:
            if not response.get("success"):
                raise RuntimeError(response.get("error", "unknown Home Assistant error"))
            return response["result"]


def main() -> None:
    ws = websocket.create_connection("ws://10.1.20.2:8123/api/websocket", timeout=15)
    try:
        assert json.loads(ws.recv())["type"] == "auth_required"
        ws.send(json.dumps({"type": "auth", "access_token": token()}))
        assert json.loads(ws.recv())["type"] == "auth_ok"

        prefs = request(ws, {"id": 1, "type": "energy/get_prefs"})
        backup = Path("tmp") / f"ha-energy-prefs-before-stadtwasser-vm-{int(time.time())}.json"
        backup.write_text(json.dumps(prefs, ensure_ascii=False, indent=2), encoding="utf-8")

        matches = [
            source
            for source in prefs["energy_sources"]
            if source.get("type") == "water" and source.get("name") == "Stadtwasser"
        ]
        if len(matches) != 1:
            raise RuntimeError(f"expected one Stadtwasser energy source, found {len(matches)}")
        matches[0]["stat_energy_from"] = VALUE_ENTITY
        matches[0]["stat_rate"] = RATE_ENTITY

        request(ws, {"id": 2, "type": "energy/save_prefs", **prefs})
        verify = request(ws, {"id": 3, "type": "energy/get_prefs"})
        saved = [
            source
            for source in verify["energy_sources"]
            if source.get("type") == "water" and source.get("name") == "Stadtwasser"
        ]
        if len(saved) != 1 or saved[0].get("stat_energy_from") != VALUE_ENTITY:
            raise RuntimeError(f"Stadtwasser source verification failed: {saved!r}")
        print(json.dumps(saved[0], ensure_ascii=False, indent=2))
        print(f"backup={backup.resolve()}")
    finally:
        ws.close()


if __name__ == "__main__":
    main()
