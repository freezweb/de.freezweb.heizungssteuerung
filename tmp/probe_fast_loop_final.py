"""Five-minute read-only live acceptance; no actuator commands."""
import json
import time
import uuid
from pathlib import Path

import paho.mqtt.client as mqtt
import yaml

cfg = yaml.safe_load(Path('/opt/heizung/config/mqtt.yaml').read_text())
broker = cfg['broker']
base = cfg.get('topics', {}).get('base', 'heizung')
windows, states, latest = [], [], {}
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='fast-loop-final-' + uuid.uuid4().hex[:8])
if broker.get('user'):
    client.username_pw_set(broker['user'], broker.get('passwort'))

def connected(c, userdata, flags, rc, props):
    c.subscribe([(base + topic, 0) for topic in (
        '/prodino_pool/#', '/keller_relais/#', '/brunnen/zyklus/state', '/brunnen/state')])

def received(c, userdata, msg):
    text = msg.payload.decode()
    latest[msg.topic] = text
    if msg.topic.endswith('/brunnen/zyklus/state') and not msg.retain:
        windows.append({'received_ts': time.time(), **json.loads(text)})
    if msg.topic.endswith('/brunnen/state'):
        states.append({'received_ts': time.time(), **json.loads(text)})

client.on_connect = connected
client.on_message = received
client.connect(broker['host'], broker.get('port', 1883))
started = time.time()
end = time.monotonic() + 300
next_report = time.monotonic() + 30
try:
    while time.monotonic() < end:
        client.loop(timeout=1)
        if time.monotonic() >= next_report:
            next_report += 30
            print(json.dumps({'elapsed_s': round(time.time() - started),
                'windows': len(windows), 'max_ms': max((w['max_ms'] for w in windows), default=None),
                'slow_cycles': sum(w['slow_cycles'] for w in windows),
                'pool_online': latest.get(base + '/prodino_pool/online'),
                'keller_online': latest.get(base + '/keller_relais/online')}), flush=True)
finally:
    client.disconnect()
result = {'started_ts': started, 'ended_ts': time.time(), 'windows': windows,
          'states': states, 'latest': latest}
Path('/tmp/fast-loop-final-20260911.json').write_text(json.dumps(result, indent=2))
print(json.dumps({'finished': True, 'windows': windows, 'state_count': len(states),
    'pump_active_seen': any(s['active'] for s in states), 'latest': latest}), flush=True)
