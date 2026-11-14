import sys
import argparse
import json
import urllib.request
import urllib.parse
from datetime import datetime, timedelta, timezone
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from update_ha_heizung_hydraulik import token

ids = [
 'binary_sensor.heizung_hauptsteuerung_brauchwasser_ladung_aktiv',
 'sensor.heizung_hauptsteuerung_brauchwasser_ladegrund',
 'sensor.heizung_hauptsteuerung_pool_speicher_soll',
 'sensor.heizung_hauptsteuerung_pool_speicher_pool_ist',
 'sensor.heizung_hauptsteuerung_pool_speicher_regelgrund',
 'sensor.heizung_hauptsteuerung_bw_oben',
 'sensor.pool_pool_temperatur',
 'binary_sensor.heizung_hauptsteuerung_ausgang_olbrenner_freigabe',
 'binary_sensor.heizung_hauptsteuerung_ausgang_ladepumpe_brauchwasser',
 'binary_sensor.heizung_hauptsteuerung_oelbrenner_betriebsmeldung',
 'sensor.heizung_hauptsteuerung_vl_sammel',
 'sensor.heizung_hauptsteuerung_rl_sammel',
]
now = datetime.now(timezone.utc)
parser = argparse.ArgumentParser()
parser.add_argument('--since')
parser.add_argument('--output', default='pool-history-before-filter.json')
args = parser.parse_args()
start = datetime.fromisoformat(args.since) if args.since else now - timedelta(hours=6)
url = 'http://10.1.20.2:8123/api/history/period/' + start.isoformat() + '?' + urllib.parse.urlencode({
 'filter_entity_id': ','.join(ids), 'end_time': now.isoformat(), 'minimal_response': '1'})
request = urllib.request.Request(url, headers={'Authorization': 'Bearer ' + token()})
with urllib.request.urlopen(request, timeout=45) as response:
    data = json.load(response)
Path(__file__).with_name(args.output).write_text(json.dumps(data), encoding='utf-8')
series = {items[0]['entity_id']: items for items in data if items}
def timestamp(item):
    return datetime.fromisoformat(item['last_changed'])
active = series[ids[0]]
interruptions = []
for a, b, c in zip(active, active[1:], active[2:]):
    if (a['state'], b['state'], c['state']) == ('on', 'off', 'on'):
        duration = (timestamp(c) - timestamp(b)).total_seconds()
        if duration <= 5:
            interruptions.append((timestamp(b), duration))
print('INTERVAL', start.isoformat(), now.isoformat())
print('COUNTS', {key: len(values) for key, values in series.items()})
print('SHORT_INTERRUPTION_COUNT', len(interruptions))
if args.since:
    print('HEATING_STATES', [(v['last_changed'], v['state']) for v in active])
    print('POOL_REASONS', [(v['last_changed'], v['state']) for v in series.get(ids[4], [])])
    print('PUMP_STATES', [(v['last_changed'], v['state']) for v in series.get(ids[8], [])])
for t, seconds in interruptions[-6:]:
    print('\nINTERRUPTION', t.isoformat(), seconds)
    for key in ids[1:]:
        values = series.get(key, [])
        before = [v for v in values if timestamp(v) < t - timedelta(seconds=3)]
        nearby = [v for v in values if t - timedelta(seconds=3) <= timestamp(v) <= t + timedelta(seconds=seconds+3)]
        print(key, [(v['last_changed'], v['state']) for v in before[-1:] + nearby])
