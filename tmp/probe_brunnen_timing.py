"""Read-only, bounded live observation; run on the RevPi."""
import json
import time
import uuid
from datetime import datetime, timezone
from pathlib import Path
import yaml
import paho.mqtt.client as mqtt

cfg = yaml.safe_load(Path('/opt/heizung/config/mqtt.yaml').read_text())
b = cfg['broker']
base = cfg.get('topics', {}).get('base', 'heizung')
windows, samples, transitions = [], [], []
client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2, client_id='brunnen-readonly-' + uuid.uuid4().hex[:8])
if b.get('user'):
    client.username_pw_set(b['user'], b.get('passwort'))
def connect(c, u, f, rc, p):
    c.subscribe([(base+'/brunnen/zyklus/state', 0), (base+'/brunnen/state', 0)])
def message(c, u, m):
    value = json.loads(m.payload)
    at = datetime.now(timezone.utc).isoformat()
    if m.topic.endswith('/zyklus/state'):
        windows.append({'at':at, **value})
    else:
        samples.append({'at':at, **value})
        if not transitions or transitions[-1]['active'] != value['active']:
            transitions.append({'at':at, 'active':value['active'], 'reason':value['reason']})
client.on_connect = connect
client.on_message = message
client.connect(b['host'], b.get('port', 1883))
end = time.monotonic() + 100
try:
    while time.monotonic() < end:
        client.loop(timeout=1)
finally:
    client.disconnect()
Path('/tmp/brunnen-fastlane-20260911/observation.json').write_text(
    json.dumps({'windows':windows, 'samples':samples}), encoding='utf-8')
pressures = [s['pressure_bar'] for s in samples if s.get('pressure_bar') is not None]
print(json.dumps({'windows':windows, 'sample_count':len(samples), 'transitions':transitions,
    'pressure_min':min(pressures) if pressures else None,
    'pressure_max':max(pressures) if pressures else None,
    'speed_max':max((s['speed_pct'] for s in samples), default=None),
    'last':samples[-1] if samples else None}), flush=True)
