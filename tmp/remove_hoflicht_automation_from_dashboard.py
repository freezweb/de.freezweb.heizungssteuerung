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
backup=pathlib.Path('tmp') / f"ha-dashboard-og-before-remove-hoflicht-automation-switch-{datetime.datetime.now().strftime('%Y%m%d-%H%M%S')}.json"
backup.write_text(json.dumps(cfg, ensure_ascii=False, indent=2), encoding='utf-8')
view=next(v for v in cfg['views'] if v.get('path')=='garage')
section=next(s for s in view.get('sections', []) if s.get('_freezweb_marker')=='hoflicht_bewegungsmelder_freigaben')
for card in section.get('cards', []):
    if isinstance(card.get('entities'), list):
        card['entities']=[e for e in card['entities'] if not (isinstance(e, dict) and e.get('entity')=='automation.hoflicht_gemeinsame_bewegungsschaltung')]
req({'type':'lovelace/config/save','url_path':'dashboard-og','config':cfg})
new=req({'type':'lovelace/config','url_path':'dashboard-og'})
newview=next(v for v in new['views'] if v.get('path')=='garage')
newsection=next(s for s in newview.get('sections', []) if s.get('_freezweb_marker')=='hoflicht_bewegungsmelder_freigaben')
entities=[]
for c in newsection.get('cards', []):
    if 'entity' in c: entities.append(c['entity'])
    if isinstance(c.get('entities'), list):
        for e in c['entities']:
            if isinstance(e, dict): entities.append(e.get('entity'))
print(json.dumps({'backup':str(backup),'automation_visible':'automation.hoflicht_gemeinsame_bewegungsschaltung' in entities,'entities':entities}, ensure_ascii=False, indent=2))
ws.close()
