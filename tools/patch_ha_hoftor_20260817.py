"""Repair the live Home Assistant gate-camera automations.

The script reads the HA token from the existing VS Code MCP configuration,
backs up every touched automation, patches the live storage automation, and
reloads automations only after all writes succeeded.
"""

from __future__ import annotations

import json
import os
from copy import deepcopy
from datetime import datetime
from pathlib import Path
from urllib.error import HTTPError
from urllib.request import Request, urlopen


HA_BASE = "http://10.1.20.2:8123"
CAMERA = "camera.g3_bullet_high_resolution_channel_4"
MOTION = "binary_sensor.g3_bullet_bewegung_4"
LIGHT_BARRIER = "binary_sensor.tor_lichtschranke"
ROOT = Path(__file__).resolve().parents[1]


def load_auth() -> str:
    path = Path(os.environ["APPDATA"]) / "Code" / "User" / "mcp.json"
    with path.open(encoding="utf-8") as handle:
        config = json.load(handle)
    return config["servers"]["HomeAssistant"]["headers"]["Authorization"]


AUTH = load_auth()


def api(path: str, method: str = "GET", data: dict | None = None):
    body = None if data is None else json.dumps(data, ensure_ascii=False).encode("utf-8")
    request = Request(
        f"{HA_BASE}{path}",
        data=body,
        method=method,
        headers={"Authorization": AUTH, "Content-Type": "application/json"},
    )
    try:
        with urlopen(request, timeout=60) as response:
            payload = response.read()
    except HTTPError as error:
        detail = error.read().decode("utf-8", errors="replace")
        raise RuntimeError(f"HA {method} {path} failed: {error.code} {detail}") from error
    return json.loads(payload) if payload else None


def action_index(actions: list[dict], *, response_variable: str | None = None) -> int:
    for index, action in enumerate(actions):
        if response_variable and action.get("response_variable") == response_variable:
            return index
    raise ValueError(f"Action not found: response_variable={response_variable!r}")


def ai_classify(response_variable: str) -> dict:
    return {
        "action": "hoftor_vision.classify_ai",
        "data": {"entity_id": CAMERA},
        "response_variable": response_variable,
    }


def local_classify(response_variable: str) -> dict:
    return {
        "action": "hoftor_vision.classify",
        "data": {"entity_id": CAMERA},
        "response_variable": response_variable,
    }


def safe_no_motion_wait(timeout: str = "00:01:00") -> dict:
    return {
        "wait_template": (
            f"{{{{ is_state('{MOTION}', 'off') and "
            f"is_state('{LIGHT_BARRIER}', 'off') }}}}"
        ),
        "timeout": timeout,
        "continue_on_timeout": False,
    }


def patch_camera_checked(config: dict) -> dict:
    config = deepcopy(config)
    config["description"] = (
        "Prueft jeden Fahrwunsch lokal und bestaetigt eine unklare lokale "
        "Endlage durch zwei uebereinstimmende KI-Auswertungen. Erst danach "
        "wird genau eine RevPi-Freigabe gesendet."
    )
    actions = config["actions"]
    local_index = action_index(actions, response_variable="vision")

    # Remove an older copy when the patch is run again.
    actions[:] = [
        action
        for action in actions
        if action.get("response_variable") not in {"fallback_ai_first", "fallback_ai_second"}
        and action.get("alias") != "KI-bestaetigte Endlage als lokale Referenz sichern"
        and action.get("alias") != "KI-Doppelpruefung kurz entkoppeln"
    ]
    local_index = action_index(actions, response_variable="vision")
    actions[local_index + 1 : local_index + 1] = [
        ai_classify("fallback_ai_first"),
        {"delay": "00:00:02", "alias": "KI-Doppelpruefung kurz entkoppeln"},
        ai_classify("fallback_ai_second"),
    ]

    variables_index = local_index + 4
    actions[variables_index] = {
        "variables": {
            "local_reason": "{{ vision.reason | default('keine_auswertung') }}",
            "local_position": "{{ vision.position | default('unklar') | lower }}",
            "ai_first_position": "{{ fallback_ai_first.position | default('unklar') | lower }}",
            "ai_first_confidence": "{{ fallback_ai_first.confidence | default(0) | float(0) }}",
            "ai_second_position": "{{ fallback_ai_second.position | default('unklar') | lower }}",
            "ai_second_confidence": "{{ fallback_ai_second.confidence | default(0) | float(0) }}",
            "ai_double_confirmed": (
                "{{ ai_first_position in ['offen', 'geschlossen'] and "
                "ai_first_position == ai_second_position and "
                "(ai_first_confidence | float(0)) >= 0.95 and "
                "(ai_second_confidence | float(0)) >= 0.95 }}"
            ),
            "position": (
                "{{ local_position if local_position in ['offen', 'geschlossen'] "
                "else ai_second_position if ai_double_confirmed else 'unklar' }}"
            ),
            "reason": (
                "{{ local_reason if local_position in ['offen', 'geschlossen'] "
                "else 'ki_doppelt_bestaetigt' if ai_double_confirmed else local_reason }}"
            ),
        }
    }

    actions.insert(
        variables_index + 1,
        {
            "alias": "KI-bestaetigte Endlage als lokale Referenz sichern",
            "if": [
                {
                    "condition": "template",
                    "value_template": (
                        "{{ local_position not in ['offen', 'geschlossen'] and "
                        "ai_double_confirmed }}"
                    ),
                }
            ],
            "then": [
                {
                    "action": "hoftor_vision.capture_reference",
                    "data": {
                        "entity_id": CAMERA,
                        "position": "{{ position }}",
                        "label": (
                            "{{ 'auto_nacht' if is_state(" 
                            "'binary_sensor.g3_bullet_ist_dunkel_4', 'on') else 'auto_tag' }}"
                        ),
                    },
                }
            ],
        },
    )

    # Closing must never continue after a movement/light-barrier timeout.
    for action in actions:
        if "wait_template" in action:
            action["wait_template"] = (
                "{{ command == 'oeffnen_ganz' or "
                f"(is_state('{MOTION}', 'off') and is_state('{LIGHT_BARRIER}', 'off')) }}}}"
            )
            action["continue_on_timeout"] = False

    # Make Telegram messages describe the real fallback source.
    choose = next(action for action in actions if "choose" in action and "default" in action)
    for branch in choose["choose"]:
        for step in branch.get("sequence", []):
            message = step.get("data", {}).get("message")
            if message and "lokale Kameraauswertung ist unklar" in message:
                step["data"]["message"] = (
                    "Hoftor: Fahrwunsch nicht freigegeben. Lokale Auswertung und "
                    "KI-Doppelpruefung lieferten keine sichere Endlage "
                    "(lokal: {{ local_position }} / {{ local_reason }}, "
                    "KI: {{ ai_first_position }} {{ ai_first_confidence }} / "
                    "{{ ai_second_position }} {{ ai_second_confidence }})."
                )
    return config


def patch_reference_maintenance(config: dict) -> dict:
    config = deepcopy(config)
    config["description"] = (
        "Leitet die Startendlage aus zwei uebereinstimmenden KI-Bildern ab, "
        "erneuert lokale Tag-/Nacht-Referenzen und beendet jeden Lauf in der "
        "sicheren Endlage geschlossen."
    )
    actions = config["actions"]
    actions[0]["variables"] = {
        "start_status": "{{ states('sensor.heizung_hauptsteuerung_tor_status') }}",
        "ref_label": (
            "{{ 'auto_nacht' if is_state('binary_sensor.g3_bullet_ist_dunkel_4', 'on') "
            "else 'auto_tag' }}"
        ),
        "old_reason": (
            "{{ states('sensor.hoftor_kameraauswertung_hoftor_kamera_auswertungsgrund') }}"
        ),
    }

    first_ai = action_index(actions, response_variable="current_ai_check")
    if not any(a.get("response_variable") == "current_ai_check_confirm" for a in actions):
        actions[first_ai + 1 : first_ai + 1] = [
            {"delay": "00:00:02"},
            ai_classify("current_ai_check_confirm"),
        ]
    current_vars = next(
        action["variables"]
        for action in actions
        if "variables" in action and "current_ai_position" in action["variables"]
    )
    current_vars.update(
        {
            "current_ai_confirm_position": (
                "{{ current_ai_check_confirm.position | default('unklar') | lower }}"
            ),
            "current_ai_confirm_confidence": (
                "{{ current_ai_check_confirm.confidence | default(0) | float(0) }}"
            ),
            "start_position": "{{ current_ai_position }}",
            "opposite_position": (
                "{{ 'offen' if current_ai_position == 'geschlossen' else 'geschlossen' }}"
            ),
            "drive_opposite_command": (
                "{{ 'oeffnen_ganz' if current_ai_position == 'geschlossen' else 'schliessen' }}"
            ),
            "return_command": "schliessen",
        }
    )

    initial_choose = next(
        action for action in actions if "choose" in action and any(
            "current_ai_position == start_position" in condition.get("value_template", "")
            for branch in action["choose"]
            for condition in branch.get("conditions", [])
        )
    )
    initial_condition = initial_choose["choose"][0]["conditions"][0]
    initial_condition["value_template"] = (
        "{{ current_ai_position in ['offen', 'geschlossen'] and "
        "current_ai_position == current_ai_confirm_position and "
        "(current_ai_confidence | float(0)) >= 0.95 and "
        "(current_ai_confirm_confidence | float(0)) >= 0.95 and "
        "current_local_position != opposite_position }}"
    )
    initial_choose["default"][0]["data"]["message"] = (
        "Hoftor: Referenzpflege abgebrochen. Die aktuelle Endlage wurde nicht "
        "zweimal sicher erkannt. KI: {{ current_ai_position }} / "
        "{{ current_ai_confidence }} und {{ current_ai_confirm_position }} / "
        "{{ current_ai_confirm_confidence }}. Lokal: {{ current_local_position }} / "
        "{{ current_local_check.reason | default('unbekannt') }}. Es wird nicht gefahren."
    )

    # Existing travel waits must stop the sequence if the area is not clear.
    for action in actions:
        if "wait_template" in action:
            action.update(safe_no_motion_wait(action.get("timeout", "00:01:00")))

    return_index = next(
        index
        for index, action in enumerate(actions)
        if action.get("action") == "mqtt.publish"
        and action.get("data", {}).get("topic") == "heizung/tor/freigabe/cmd"
        and "return_command" in str(action.get("data", {}).get("payload", ""))
    )
    if return_index == 0 or "wait_template" not in actions[return_index - 1]:
        actions.insert(return_index, safe_no_motion_wait())

    final_ai = action_index(actions, response_variable="final_ai_check")
    if not any(a.get("response_variable") == "final_ai_check_confirm" for a in actions):
        actions[final_ai + 1 : final_ai + 1] = [
            {"delay": "00:00:02"},
            ai_classify("final_ai_check_confirm"),
        ]
    final_vars = next(
        action["variables"]
        for action in actions
        if "variables" in action and "final_ai_position" in action["variables"]
    )
    final_vars.update(
        {
            "final_ai_confirm_position": (
                "{{ final_ai_check_confirm.position | default('unklar') | lower }}"
            ),
            "final_ai_confirm_confidence": (
                "{{ final_ai_check_confirm.confidence | default(0) | float(0) }}"
            ),
        }
    )
    final_choose = next(
        action for action in actions if "choose" in action and any(
            "final_ai_position == start_position" in condition.get("value_template", "")
            for branch in action["choose"]
            for condition in branch.get("conditions", [])
        )
    )
    final_choose["choose"][0]["conditions"][0]["value_template"] = (
        "{{ final_ai_position == 'geschlossen' and "
        "final_ai_confirm_position == 'geschlossen' and "
        "(final_ai_confidence | float(0)) >= 0.95 and "
        "(final_ai_confirm_confidence | float(0)) >= 0.95 and "
        "final_local_position != 'offen' }}"
    )
    success = final_choose["choose"][0]["sequence"]
    success[0]["data"]["payload"] = "geschlossen"
    success.insert(
        0,
        {
            "action": "hoftor_vision.capture_reference",
            "data": {
                "entity_id": CAMERA,
                "position": "geschlossen",
                "label": "{{ ref_label }}",
            },
        },
    )
    success[-1]["data"]["message"] = (
        "Referenzpflege {{ ref_label }} beendet. Das Tor wurde durch zwei "
        "KI-Bilder als geschlossen bestaetigt."
    )
    final_choose["default"][0]["data"]["message"] = (
        "Hoftor: WARNUNG. Die abschliessende sichere Endlage geschlossen wurde "
        "nicht zweimal bestaetigt. KI: {{ final_ai_position }} / "
        "{{ final_ai_confidence }} und {{ final_ai_confirm_position }} / "
        "{{ final_ai_confirm_confidence }}. Lokal: {{ final_local_position }} / "
        "{{ final_local_check.reason | default('unbekannt') }}. Die automatische "
        "Referenzpflege wird abgeschaltet."
    )

    # Correct the misleading old text: the final destination is always closed.
    for action in actions:
        for step in action.get("default", []):
            message = step.get("data", {}).get("message")
            if message and "Rueckfahrt zur Startendlage" in message:
                step["data"]["message"] = message.replace(
                    "Rueckfahrt zur Startendlage wird ausgefuehrt",
                    "Fahrt in die sichere Endlage geschlossen wird ausgefuehrt",
                )
    return config


def patch_geofence_messages(config: dict) -> dict:
    config = deepcopy(config)
    config["alias"] = "Gartentor - Auto/Charger mit Kamerapruefung"
    config["description"] = (
        "Leitet die vier Auto-/Geofence-Ereignisse als echte Fahrwuensche weiter. "
        "Die Fahrt erfolgt erst nach sicherer Kamera- und Sicherheitspruefung."
    )
    text_by_trigger = {
        "plugged_in": ("Auto im Geofence und angesteckt", "Tor wird geschlossen"),
        "unplugged": ("Auto im Geofence und abgesteckt", "Tor wird geoeffnet"),
        "left_geofence": ("Auto verlaesst den Geofence und ist abgesteckt", "Tor wird geschlossen"),
        "entered_geofence": ("Auto kommt in den Geofence und ist abgesteckt", "Tor wird geoeffnet"),
    }
    choose = config["actions"][1]["choose"]
    for branch in choose:
        trigger_id = next(
            condition["id"]
            for condition in branch["conditions"]
            if condition.get("condition") == "trigger"
        )
        reason, action_text = text_by_trigger[trigger_id]
        telegram = next(
            step for step in branch["sequence"] if step.get("action") == "telegram_bot.send_message"
        )
        telegram["data"]["parse_mode"] = "html"
        telegram["data"]["message"] = (
            "🚧 <b>Gartentor-Automatik</b>\n\n"
            f"• <b>Auslöser:</b> {reason}\n"
            f"• <b>Aktion:</b> {action_text}\n"
            "• <b>Status:</b> Person {{ person_state }}, Auto {{ car_state }}"
        )
    return config


def main() -> None:
    ids = {
        "hoftor_camera_checked_drive_v1": patch_camera_checked,
        "hoftor_auto_reference_selftest_v1": patch_reference_maintenance,
        "gartentor_test_v1": patch_geofence_messages,
    }
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S")
    backup_dir = ROOT / "tmp" / f"ha-hoftor-before-{stamp}"
    backup_dir.mkdir(parents=True, exist_ok=False)
    originals: dict[str, dict] = {}

    for automation_id in ids:
        config = api(f"/api/config/automation/config/{automation_id}")
        originals[automation_id] = config
        (backup_dir / f"{automation_id}.json").write_text(
            json.dumps(config, ensure_ascii=False, indent=2), encoding="utf-8"
        )

    written: list[str] = []
    try:
        for automation_id, patcher in ids.items():
            updated = patcher(originals[automation_id])
            api(
                f"/api/config/automation/config/{automation_id}",
                method="POST",
                data=updated,
            )
            written.append(automation_id)
        api("/api/services/automation/reload", method="POST", data={})
    except Exception:
        for automation_id in written:
            api(
                f"/api/config/automation/config/{automation_id}",
                method="POST",
                data=originals[automation_id],
            )
        if written:
            api("/api/services/automation/reload", method="POST", data={})
        raise

    print(f"Patched {len(written)} automations; backup: {backup_dir}")


if __name__ == "__main__":
    main()
