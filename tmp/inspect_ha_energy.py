from __future__ import annotations

import json
import os
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "pylib"))
import websocket


def token() -> str:
    path = Path(os.environ["APPDATA"]) / "Code" / "User" / "mcp.json"
    data = json.loads(path.read_text(encoding="utf-8"))
    return data["servers"]["HomeAssistant"]["headers"]["Authorization"].removeprefix(
        "Bearer "
    ).strip()


def main() -> None:
    ws = websocket.create_connection("ws://10.1.20.2:8123/api/websocket", timeout=15)
    try:
        assert json.loads(ws.recv())["type"] == "auth_required"
        ws.send(json.dumps({"type": "auth", "access_token": token()}))
        assert json.loads(ws.recv())["type"] == "auth_ok"
        ws.send(json.dumps({"id": 1, "type": "energy/get_prefs"}))
        while True:
            response = json.loads(ws.recv())
            if response.get("id") == 1:
                if not response.get("success"):
                    raise RuntimeError(response.get("error"))
                print(json.dumps(response["result"], ensure_ascii=False, indent=2))
                return
    finally:
        ws.close()


if __name__ == "__main__":
    main()
