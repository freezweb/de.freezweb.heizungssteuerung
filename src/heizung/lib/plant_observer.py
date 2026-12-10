"""Unified, read-only plant telemetry. Never issues heat or actuator commands."""
from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

TEMPERATURES = {
    "keller_vl": "Keller Zulauf",
    "keller_rl": "Keller Ruecklauf",
    "warmwasser_vl": "Warmwasser Vorlauf",
    "zirkulation_rl": "Warmwasser Zirkulationsruecklauf",
}
ROOMS = ("eg_bad", "eg_flur", "eg_kueche", "eg_wohnzimmer", "og_bad", "og_flur",
         "og_buero", "og_schlafzimmer", "og_sauna", "og_kinderzimmer")
ROOM_WINDOWS = {"og_schlafzimmer": "og_schlafzimmer_fenster_offen"}
SPECS = {key: (-10, 110, 900) for key in TEMPERATURES}
# Contact state may remain unchanged; transport freshness still applies.
SPECS.update({key: (0, 1, None) for key in ROOM_WINDOWS.values()})
for room in ROOMS:
    SPECS[room + "_temperatur"] = (-10, 50, 21600)
    SPECS[room + "_soll"] = (4, 35, None)
    SPECS[room + "_regler_pct"] = (0, 100, None)
    for valve in range(1, 4 if room == "eg_wohnzimmer" else 2):
        SPECS[f"{room}_ventil_{valve}"] = (0, 100, 900)


def finite(value: Any) -> bool:
    return not isinstance(value, bool) and isinstance(value, (int, float)) and math.isfinite(value)


@dataclass(frozen=True)
class PlantTelemetry:
    sent_at: float
    received_at: float
    samples: dict[str, dict[str, Any]]

    @classmethod
    def parse(cls, payload: Any, now: float) -> PlantTelemetry | None:
        if not isinstance(payload, dict) or payload.get("version") != 1 or not finite(now):
            return None
        sent = payload.get("sent_at")
        if not finite(sent) or not -15 <= now-sent <= 90:
            return None
        raw = payload.get("samples")
        if not isinstance(raw, dict):
            return None
        samples = {}
        for key, (low, high, _age) in SPECS.items():
            item = raw.get(key)
            if not isinstance(item, dict):
                continue
            value, observed = item.get("value"), item.get("observed_at")
            source = item.get("source")
            if (finite(value) and low <= value <= high and finite(observed)
                    and 0 < observed <= sent+15 and isinstance(source, str) and len(source) <= 160):
                samples[key] = {"value": float(value), "observed_at": float(observed), "source": source}
        return cls(float(sent), now, samples)

    def value(self, key: str, now: float) -> float | None:
        if not finite(now) or not 0 <= now-self.received_at <= 90 or not -15 <= now-self.sent_at <= 90:
            return None
        sample = self.samples.get(key)
        if sample is None:
            return None
        age = now-sample["observed_at"]
        max_age = SPECS[key][2]
        if age < -15 or (max_age is not None and age > max_age):
            return None
        return sample["value"]


def plant_state(telemetry, local, demands, now):
    values = {key: telemetry.value(key, now) if telemetry is not None else None for key in SPECS}
    # Local RTD faults are not physical temperatures; do not turn them into deltas.
    local = {key: float(value) if finite(value) and -10 <= value <= 110 else None for key, value in local.items()}
    def delta(a, b):
        return round(a-b, 2) if a is not None and b is not None else None
    differences = {
        "quelle_keller": delta(local.get("vl_sammel"), values["keller_vl"]),
        "keller_spreizung": delta(values["keller_vl"], values["keller_rl"]),
        "warmwasser_spreizung": delta(values["warmwasser_vl"], values["zirkulation_rl"]),
    }
    hints = []
    for name in ("fbh_eg", "hk_backup"):
        demand = demands.get(name)
        target = getattr(demand, "vl_soll", None)
        actual = local.get(name+"_vl")
        if demand and demand.aktiv and finite(target) and actual is not None and target-actual > 1:
            hints.append(name+"_vorlauf_unter_soll")
    active = any(getattr(demands.get(name), "aktiv", False) for name in ("fbh_eg", "hk_backup"))
    if active and differences["quelle_keller"] is not None and differences["quelle_keller"] > 10:
        hints.append("quelle_keller_temperaturdifferenz")
    missing = [key for key in TEMPERATURES if values[key] is None]
    missing += [key for key, value in local.items() if value is None]
    status = "messwerte_unvollstaendig" if missing else "temperaturabweichung" if hints else "keine_temperaturabweichung"
    return {"status": status, "observed_at": now, "values": values, "local": local,
            "differences": differences, "hints": hints, "missing": missing,
            "sources": telemetry.samples if telemetry else {},
            "flow_measured": False, "mixer_positions_measured": False,
            "mode": "diagnose_ohne_stellbefehle"}


def publish_discovery(mqtt, prefix, device, publish_entity):
    topic = f"{mqtt.base}/anlage/state"
    publish_entity(mqtt, prefix, "sensor", "anlage_status", {
        "name": "Gesamtanlage Status", "state_topic": topic,
        "value_template": "{{ value_json.status }}", "json_attributes_topic": topic,
        "json_attributes_template": "{{ {'hints': value_json.hints, 'missing': value_json.missing, 'mode': value_json.mode, 'flow_measured': false, 'mixer_positions_measured': false} | to_json }}",
        "expire_after": 90, "device": device, "icon": "mdi:pipe"})
    for key, title in TEMPERATURES.items():
        publish_entity(mqtt, prefix, "sensor", "anlage_"+key, {
            "name": title, "state_topic": topic,
            "value_template": "{{ value_json['values']['"+key+"'] if value_json['values']['"+key+"'] is number else 'None' }}",
            "device_class": "temperature", "state_class": "measurement",
            "unit_of_measurement": "°C", "expire_after": 90, "device": device})
    for key, title in [("quelle_keller", "Differenz Quelle zu Keller"),
                       ("keller_spreizung", "Keller Spreizung"),
                       ("warmwasser_spreizung", "Warmwasser Spreizung")]:
        publish_entity(mqtt, prefix, "sensor", "anlage_"+key, {
            "name": title, "state_topic": topic,
            "value_template": "{{ value_json.differences['"+key+"'] if value_json.differences['"+key+"'] is number else 'None' }}",
            "state_class": "measurement", "unit_of_measurement": "K",
            "expire_after": 90, "device": device})
