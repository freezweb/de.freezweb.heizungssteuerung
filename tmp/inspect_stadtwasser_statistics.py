from __future__ import annotations

import json
import os
import sys
from datetime import datetime, timedelta, timezone
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "pylib"))
import websocket


ENTITY = "sensor.stadtwasser_vm_erkennung_stadtwasser_vm_zahlerstand"


def token() -> str:
    data = json.loads(
        (Path(os.environ["APPDATA"]) / "Code" / "User" / "mcp.json").read_text(
            encoding="utf-8"
        )
    )
    return data["servers"]["HomeAssistant"]["headers"]["Authorization"].removeprefix(
        "Bearer "
    ).strip()


def request(ws, message: dict) -> dict:
    ws.send(json.dumps(message))
    while True:
        response = json.loads(ws.recv())
        if response.get("id") == message["id"]:
            if not response.get("success"):
                raise RuntimeError(response.get("error"))
            return response["result"]


def main() -> None:
    ws = websocket.create_connection("ws://10.1.20.2:8123/api/websocket", timeout=15)
    try:
        assert json.loads(ws.recv())["type"] == "auth_required"
        ws.send(json.dumps({"type": "auth", "access_token": token()}))
        assert json.loads(ws.recv())["type"] == "auth_ok"
        now = datetime.now(timezone.utc)
        result = request(
            ws,
            {
                "id": 1,
                "type": "recorder/statistics_during_period",
                "start_time": (now - timedelta(hours=2)).isoformat(),
                "end_time": now.isoformat(),
                "statistic_ids": [ENTITY],
                "period": "5minute",
                "types": ["state", "sum", "change"],
            },
        )
        rows = result.get(ENTITY, [])
        print(json.dumps(rows[-12:], ensure_ascii=False, indent=2))
    finally:
        ws.close()


if __name__ == "__main__":
    main()
