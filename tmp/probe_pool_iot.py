"""Bounded passive validation of the restored Pool-Prodino and fast loop."""
import json
import time
import uuid
from pathlib import Path

import paho.mqtt.client as mqtt
import yaml

config = yaml.safe_load(Path('/opt/heizung/config/mqtt.yaml').read_text())
broker = config['broker']
base = config.get('topics', {}).get('base', 'heizung')
latest, windows, health, seen = {}, [], [], []
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='pool-iot-verify-' + uuid.uuid4().hex[:8])
if broker.get('user'):
    client.username_pw_set(broker['user'], broker.get('passwort'))

def connected(c, userdata, flags, rc, props):
    c.subscribe([(base + '/prodino_pool/#', 0), (base + '/brunnen/zyklus/state', 0)])

def message(c, userdata, msg):
    value = msg.payload.decode()
    latest[msg.topic] = value
    if msg.topic.endswith('/brunnen/zyklus/state') and not msg.retain:
        windows.append(json.loads(value))
    if msg.topic.endswith('/prodino_pool/online'):
        health.append(value)
    if msg.topic.endswith('/prodino_pool/last_seen_ts') and value:
        seen.append(int(value))

client.on_connect = connected
client.on_message = message
client.connect(broker['host'], broker.get('port', 1883))
end = time.monotonic() + 75
try:
    while time.monotonic() < end:
        client.loop(timeout=1)
finally:
    client.disconnect()
result = {'windows': windows, 'health_samples': len(health),
          'all_online': bool(health) and all(v == '1' for v in health),
          'fresh_sample_progress_s': max(seen) - min(seen) if seen else None,
          'last_seen_age_s': time.time() - max(seen) if seen else None,
          'latest': latest}
Path('/tmp/pool-iot-validation-20260911.json').write_text(json.dumps(result, indent=2))
print(json.dumps(result), flush=True)
