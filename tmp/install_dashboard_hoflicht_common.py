import json, os, sys, pathlib, datetime
sys.path.insert(0, r"tmp\pylib")
import websocket
with open(os.path.join(os.environ['APPDATA'], 'Code', 'User', 'mcp.json'), encoding='utf-8') as f:
    token=json.load(f)['servers']['HomeAssistant']['headers']['Authorization'].replace('Bearer ','')
ws=websocket.create_connection('ws://10.1.20.2:8123/api/websocket', timeout=15)
ws.recv(); ws.send(json.dumps({'type':'auth','access_token':token})); ws.recv()
def req(msg):
    req.counter += 1
    msg=dict(msg); msg['id']=req.counter
    ws.send(json.dumps(msg, ensure_ascii=False))
    while True:
        resp=json.loads(ws.recv())
        if resp.get('id')==msg['id']:
            if not resp.get('success'):
                raise RuntimeError(resp.get('error'))
            return resp['result']
req.counter=0
cfg=req({'type':'lovelace/config','url_path':'dashboard-og'})
backup=pathlib.Path('tmp') / f"ha-dashboard-og-before-hoflicht-motion-common-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
backup.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
view=next(v for v in cfg['views'] if v.get('path')=='garage')
sections=view.setdefault('sections', [])
marker='hoflicht_bewegungsmelder_freigaben'
section={
  'type':'grid',
  '_freezweb_marker': marker,
  'cards':[
    {'type':'heading','heading':'Hoflicht Bewegungsmelder','heading_style':'title'},
    {'type':'entities','title':'Gemeinsame Hoflicht-Automatik','show_header_toggle':False,'entities':[
      {'entity':'input_boolean.hoflicht_bewegungsmelder_freigabe','name':'Bewegungsmelder-Freigabe'},
      {'entity':'input_number.hoflicht_nachlauf_sollzeit','name':'Nachlauf Sollzeit'},
      {'entity':'timer.hoflicht_bewegungsmelder_nachlauf','name':'Nachlauf Restzeit'},
      {'entity':'automation.hoflicht_gemeinsame_bewegungsschaltung','name':'Gemeinsame Bewegungsschaltung'},
    ]},
    {'type':'tile','entity':'switch.garten_hoflicht_mull','name':'Hoflicht Müll','icon':'mdi:light-flood-down'},
    {'type':'tile','entity':'binary_sensor.garten_hoflicht_mull_eingang_0','name':'Müll Bewegungsmelder','icon':'mdi:motion-sensor'},
    {'type':'tile','entity':'switch.garten_hoflicht_heizung','name':'Hoflicht Heizung','icon':'mdi:light-flood-down'},
    {'type':'tile','entity':'binary_sensor.garten_hoflicht_heizung_eingang_0','name':'Heizung Bewegungsmelder','icon':'mdi:motion-sensor'},
    {'type':'tile','entity':'switch.garage_hoflicht_gemuse','name':'Hoflicht Gemüse','icon':'mdi:light-flood-down'},
    {'type':'tile','entity':'binary_sensor.garage_hoflicht_gemuse_eingang_0','name':'Gemüse Bewegungsmelder','icon':'mdi:motion-sensor'},
  ]
}
idx=next((i for i,s in enumerate(sections) if s.get('_freezweb_marker')==marker), None)
if idx is None:
    sections.append(section)
else:
    sections[idx]=section
req({'type':'lovelace/config/save','url_path':'dashboard-og','config':cfg})
new=req({'type':'lovelace/config','url_path':'dashboard-og'})
newview=next(v for v in new['views'] if v.get('path')=='garage')
installed=next(s for s in newview['sections'] if s.get('_freezweb_marker')==marker)
entities=[]
for c in installed['cards']:
    if 'entity' in c: entities.append(c['entity'])
    if isinstance(c.get('entities'), list):
        for e in c['entities']:
            if isinstance(e, dict): entities.append(e.get('entity'))
print(json.dumps({'backup':str(backup),'entities':entities}, ensure_ascii=False, indent=2))
ws.close()
