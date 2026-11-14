#!/usr/bin/env python3
"""AI-on-the-edge Stadtwasserzaehler watchdog.

Keeps a small local last-good state and repairs the AI-on-the-edge prevalue
when the device jumps to an implausible meter value. It is intentionally light:
one short status request per run, and a metrics request only while the AI flow
is actually running. It is meant to be called by a systemd timer.
"""

from __future__ import annotations

import json
import os
import re
import sys
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path


AI_BASE = os.environ.get("AI_WATERMETER_BASE", "http://10.1.20.191").rstrip("/")
SHELLY_BASE = os.environ.get("AI_WATERMETER_POWER_BASE", "http://10.1.20.114").rstrip("/")
STATE_PATH = Path(os.environ.get("AI_WATERMETER_STATE", "/var/lib/stadtwasser-watchdog/state.json"))

NUMBER_NAME = os.environ.get("AI_WATERMETER_NUMBER", "zaehlerstand")
INITIAL_GOOD_M3 = float(os.environ.get("AI_WATERMETER_INITIAL_GOOD_M3", "62.8953"))
MAX_STEP_M3 = float(os.environ.get("AI_WATERMETER_MAX_STEP_M3", "0.08"))
READ_TIMEOUT_S = float(os.environ.get("AI_WATERMETER_TIMEOUT_S", "6"))
FAILS_BEFORE_POWER_CYCLE = int(os.environ.get("AI_WATERMETER_FAILS_BEFORE_POWER_CYCLE", "3"))
MIN_POWER_CYCLE_INTERVAL_S = int(os.environ.get("AI_WATERMETER_MIN_POWER_CYCLE_INTERVAL_S", "1800"))
DELAYED_RECOVERY_S = int(os.environ.get("AI_WATERMETER_DELAYED_RECOVERY_S", "900"))


METRIC_PATTERNS = {
    "value": re.compile(
        r'ai_on_the_edge_device_flow_value\{[^}]*sequence="' + re.escape(NUMBER_NAME) + r'"[^}]*\}\s+([-+]?\d+(?:\.\d+)?)'
    ),
    "raw": re.compile(
        r'ai_on_the_edge_device_flow_raw_value\{[^}]*sequence="' + re.escape(NUMBER_NAME) + r'"[^}]*\}\s+([-+]?\d+(?:\.\d+)?)'
    ),
    "pre": re.compile(
        r'ai_on_the_edge_device_flow_pre_value\{[^}]*sequence="' + re.escape(NUMBER_NAME) + r'"[^}]*\}\s+([-+]?\d+(?:\.\d+)?)'
    ),
}


def log(message: str) -> None:
    print(f"stadtwasser-watchdog: {message}", flush=True)


def http_get(path_or_url: str, timeout: float = READ_TIMEOUT_S) -> str:
    url = path_or_url if path_or_url.startswith("http") else f"{AI_BASE}{path_or_url}"
    with urllib.request.urlopen(url, timeout=timeout) as response:
        return response.read().decode("utf-8", errors="replace")


def load_state() -> dict:
    try:
        return json.loads(STATE_PATH.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return {
            "last_good_m3": INITIAL_GOOD_M3,
            "fail_count": 0,
            "last_power_cycle": 0,
        }
    except Exception as exc:
        log(f"state unreadable, using safe defaults: {exc}")
        return {
            "last_good_m3": INITIAL_GOOD_M3,
            "fail_count": 0,
            "last_power_cycle": 0,
        }


def save_state(state: dict) -> None:
    STATE_PATH.parent.mkdir(parents=True, exist_ok=True)
    tmp = STATE_PATH.with_suffix(".tmp")
    tmp.write_text(json.dumps(state, sort_keys=True, indent=2), encoding="utf-8")
    tmp.replace(STATE_PATH)


def parse_metrics(text: str) -> dict[str, float]:
    parsed: dict[str, float] = {}
    for name, pattern in METRIC_PATTERNS.items():
        match = pattern.search(text)
        if match:
            parsed[name] = float(match.group(1))
    missing = sorted(set(METRIC_PATTERNS) - set(parsed))
    if missing:
        raise RuntimeError(f"metrics missing: {', '.join(missing)}")
    return parsed


def flow_is_delayed(status: str) -> bool:
    return "initialization" in status.lower() and "delayed" in status.lower()


def raw_is_plausible(raw: float, last_good: float) -> bool:
    if raw < last_good - 0.0005:
        return False
    return raw - last_good <= MAX_STEP_M3


def set_prevalue(value_m3: float) -> None:
    params = urllib.parse.urlencode({"numbers": NUMBER_NAME, "value": f"{value_m3:.4f}"})
    http_get(f"/setPreValue?{params}", timeout=READ_TIMEOUT_S)


def shelly_call(path: str, timeout: float = 4.0) -> bool:
    try:
        with urllib.request.urlopen(f"{SHELLY_BASE}{path}", timeout=timeout) as response:
            response.read()
        return True
    except Exception as exc:
        log(f"shelly call failed {path}: {exc}")
        return False


def power_cycle_if_allowed(state: dict) -> None:
    now = int(time.time())
    last_power_cycle = int(state.get("last_power_cycle", 0))
    if state.get("fail_count", 0) < FAILS_BEFORE_POWER_CYCLE:
        return
    if now - last_power_cycle < MIN_POWER_CYCLE_INTERVAL_S:
        log(f"AI unreachable, power cycle suppressed ({now - last_power_cycle}s since last cycle)")
        return

    log("AI unreachable repeatedly, power-cycling watermeter supply")
    off_ok = shelly_call("/rpc/Switch.Set?id=0&on=false")
    time.sleep(10)
    on_ok = shelly_call("/rpc/Switch.Set?id=0&on=true")
    if not off_ok:
        # Shelly Gen1 fallback.
        off_ok = shelly_call("/relay/0?turn=off")
        time.sleep(10)
        on_ok = shelly_call("/relay/0?turn=on")
    if on_ok:
        state["last_power_cycle"] = now
        state["fail_count"] = 0
        save_state(state)


def delete_img_tmp() -> None:
    try:
        http_get("/delete/img_tmp/?task=deldircontent", timeout=READ_TIMEOUT_S)
        log("cleared img_tmp before recovery restart")
    except Exception as exc:
        log(f"img_tmp cleanup failed: {exc}")


def recover_delayed_flow_if_needed(state: dict, status: str) -> None:
    now = int(time.time())
    delayed_since = int(state.get("delayed_since", now))
    state["delayed_since"] = delayed_since
    state["status"] = status.strip()
    state["last_status"] = now

    delayed_for = now - delayed_since
    if delayed_for < DELAYED_RECOVERY_S:
        save_state(state)
        log(f"AI flow delayed for {delayed_for}s, skipping value read: {status.strip()}")
        return

    last_recovery = int(state.get("last_delayed_recovery", 0))
    if now - last_recovery < MIN_POWER_CYCLE_INTERVAL_S:
        save_state(state)
        log(
            "AI flow still delayed, recovery suppressed "
            f"({now - last_recovery}s since last recovery)"
        )
        return

    log(f"AI flow delayed for {delayed_for}s, clearing temp images and power-cycling")
    delete_img_tmp()
    state["last_delayed_recovery"] = now
    state["fail_count"] = FAILS_BEFORE_POWER_CYCLE
    save_state(state)
    power_cycle_if_allowed(state)


def main() -> int:
    state = load_state()
    last_good = float(state.get("last_good_m3", INITIAL_GOOD_M3))

    try:
        status = http_get("/statusflow", timeout=3)
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        state["fail_count"] = int(state.get("fail_count", 0)) + 1
        save_state(state)
        log(f"AI status failed ({state['fail_count']}): {exc}")
        power_cycle_if_allowed(state)
        return 0

    if flow_is_delayed(status):
        recover_delayed_flow_if_needed(state, status)
        return 0

    state.pop("delayed_since", None)

    try:
        metrics = parse_metrics(http_get("/metrics"))
    except (urllib.error.URLError, TimeoutError, RuntimeError, OSError) as exc:
        state["fail_count"] = int(state.get("fail_count", 0)) + 1
        save_state(state)
        log(f"AI read failed ({state['fail_count']}): {exc}")
        power_cycle_if_allowed(state)
        return 0

    state["fail_count"] = 0
    raw = metrics["raw"]
    value = metrics["value"]
    pre = metrics["pre"]
    drift = abs(value - raw) > MAX_STEP_M3 or abs(pre - raw) > MAX_STEP_M3

    if raw_is_plausible(raw, last_good):
        last_good = raw
        state["last_good_m3"] = round(last_good, 4)
        state["last_ok"] = int(time.time())
    elif drift:
        log(f"raw implausible, keeping last_good={last_good:.4f} raw={raw:.4f} value={value:.4f} pre={pre:.4f}")
        save_state(state)
        return 0

    if drift:
        set_prevalue(last_good)
        verify = parse_metrics(http_get("/metrics"))
        state["last_fix"] = int(time.time())
        state["last_good_m3"] = round(last_good, 4)
        save_state(state)
        log(
            "fixed prevalue "
            f"raw={raw:.4f} old_value={value:.4f} old_pre={pre:.4f} "
            f"new_value={verify['value']:.4f} new_pre={verify['pre']:.4f}"
        )
        return 0

    save_state(state)
    log(f"OK raw={raw:.4f} value={value:.4f} pre={pre:.4f} last_good={last_good:.4f}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
