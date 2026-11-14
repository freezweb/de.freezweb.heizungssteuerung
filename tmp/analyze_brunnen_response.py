import sys, json, urllib.request, urllib.parse
from pathlib import Path
from datetime import datetime, timezone, timedelta
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / 'tools'))
from update_ha_heizung_hydraulik import token

ids = ['sensor.heizung_hauptsteuerung_brunnen_druck',
       'sensor.heizung_hauptsteuerung_ausgang_brunnen_fu_soll',
       'sensor.heizung_hauptsteuerung_brunnen_fu_soll',
       'sensor.heizung_hauptsteuerung_brunnen_regelgrund',
       'sensor.heizung_hauptsteuerung_brunnen_fluss',
       'binary_sensor.heizung_hauptsteuerung_hand_aktiv_brunnen_fu_soll',
       'binary_sensor.heizung_hauptsteuerung_brunnenpumpe_storung']
now = datetime.now(timezone.utc)
start = now - timedelta(minutes=20)
url = 'http://10.1.20.2:8123/api/history/period/' + start.isoformat() + '?' + urllib.parse.urlencode({
    'filter_entity_id': ','.join(ids), 'end_time': now.isoformat(), 'minimal_response': '1'})
with urllib.request.urlopen(urllib.request.Request(url, headers={'Authorization':'Bearer '+token()}), timeout=30) as r:
    data = json.load(r)
Path(__file__).with_name('brunnen-response-before-20260911.json').write_text(json.dumps(data), encoding='utf-8')
series = {a[0]['entity_id']:a for a in data if a}
pressure = series[ids[0]]
peak = max((v for v in pressure if v['state'] not in {'unknown','unavailable'}), key=lambda v:float(v['state']))
print('PEAK',peak)
t = datetime.fromisoformat(peak['last_changed'])
for key, values in series.items():
    if key == ids[0] or key in ids[1:3]:
        values = [v for v in values if t-timedelta(seconds=20) <= datetime.fromisoformat(v['last_changed']) <= t+timedelta(seconds=30)]
    print(key, [(v['last_changed'],v['state']) for v in values])
