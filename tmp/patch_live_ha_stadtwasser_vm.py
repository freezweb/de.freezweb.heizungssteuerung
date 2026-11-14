from __future__ import annotations

import shutil
from pathlib import Path


HOST_TARGET = Path("/mnt/data/supervisor/homeassistant/packages/heizung_mqtt.yaml")
TARGET = HOST_TARGET if HOST_TARGET.exists() else Path("/config/packages/heizung_mqtt.yaml")
BACKUP = TARGET.with_name("heizung_mqtt.yaml.bak-20260823-stadtwasser-vm")

OLD_FLOW = """          {% set fresh_rate = states('sensor.watermeter_rate_per_time_unit') %}
          {% if fresh_rate not in ['unknown', 'unavailable', 'none', ''] %}
            {{ (fresh_rate | float(0) * 1000 / 60) | round(3) }}
          {% else %}
            0
          {% endif %}"""

NEW_FLOW = """          {% set fresh_rate = states('sensor.stadtwasser_vm_erkennung_stadtwasser_vm_durchfluss') %}
          {% set problem = is_state('binary_sensor.stadtwasser_vm_erkennung_stadtwasser_vm_problem', 'on')
             or is_state('binary_sensor.stadtwasser_vm_erkennung_stadtwasser_vm_veraltet', 'on') %}
          {% set flow_l_min = fresh_rate | float(0) %}
          {% if fresh_rate not in ['unknown', 'unavailable', 'none', ''] and not problem and flow_l_min >= 0 and flow_l_min <= 50 %}
            {{ flow_l_min | round(3) }}
          {% else %}
            0
          {% endif %}"""

OLD_TOTAL = """          {% set fresh_total = states('sensor.watermeter_value') %}
          {% set fresh_raw = states('sensor.watermeter_raw') %}
          {% if fresh_total not in ['unknown', 'unavailable', 'none', ''] %}
            {{ (fresh_total | float(0) * 1000) | round(3) }}
          {% elif fresh_raw not in ['unknown', 'unavailable', 'none', ''] %}
            {{ (fresh_raw | float(0) * 1000) | round(3) }}
          {% else %}
            0
          {% endif %}"""

NEW_TOTAL = """          {% set fresh_total = states('sensor.stadtwasser_vm_erkennung_stadtwasser_vm_zahlerstand') %}
          {% if fresh_total not in ['unknown', 'unavailable', 'none', ''] %}
            {{ (fresh_total | float(0) * 1000) | round(3) }}
          {% else %}
            0
          {% endif %}"""


def replace_once(text: str, old: str, new: str, label: str) -> str:
    count = text.count(old)
    if count != 1:
        raise RuntimeError(f"expected one {label} block, found {count}")
    return text.replace(old, new, 1)


def main() -> None:
    text = TARGET.read_text(encoding="utf-8")
    text = replace_once(text, OLD_FLOW, NEW_FLOW, "flow")
    text = replace_once(text, OLD_TOTAL, NEW_TOTAL, "total")
    shutil.copy2(TARGET, BACKUP)
    temp = TARGET.with_suffix(".yaml.codex-new")
    temp.write_text(text, encoding="utf-8")
    temp.replace(TARGET)
    print(f"patched={TARGET}")
    print(f"backup={BACKUP}")


if __name__ == "__main__":
    main()
