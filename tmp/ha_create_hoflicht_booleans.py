import json, os, sys, time
sys.path.insert(0, r"tmp\pylib")
import websocket
with open(os.path.join(os.environ['APPDATA'], 'Code', 'User', 'mcp.json'), encoding='utf-8') as f:
    token=json.load(f)['servers']['HomeAssistant']['headers']['Authorization'].replace('Bearer ','')
ws=websocket.create_connection('ws://10.1.20.2:8123/api/websocket', timeout=15)
ws.recv()
ws.send(json.dumps({'type':'auth','access_token':token}))
auth=json.loads(ws.recv())
if auth.get('type')!='auth_ok': raise SystemExit(auth)
next_id=1

def req(msg):
    global next_id
    msg=dict(msg)
    msg['id']=next_id; next_id+=1
    ws.send(json.dumps(msg, ensure_ascii=False))
    while True:
        resp=json.loads(ws.recv())
        if resp.get('id')==msg['id']:
            return resp

wanted = [
    ('hoflicht_mull_bewegungsmelder_freigabe', 'Hoflicht Müll Bewegungsmelder Freigabe'),
    ('hoflicht_heizung_bewegungsmelder_freigabe', 'Hoflicht Heizung Bewegungsmelder Freigabe'),
    ('hoflicht_gemuse_bewegungsmelder_freigabe', 'Hoflicht Gemüse Bewegungsmelder Freigabe'),
]
existing = {item['id']: item for item in req({'type':'input_boolean/list'})['result']}
created=[]
for eid, name in wanted:
    if eid not in existing:
        resp=req({'type':'input_boolean/create','name':name,'icon':'mdi:motion-sensor'})
        if not resp.get('success'):
            raise RuntimeError(f'create {eid} failed: {resp}')
        created.append(resp.get('result'))
# after create names might be slugged, verify all desired ids exist
final = {item['id']: item for item in req({'type':'input_boolean/list'})['result']}
missing=[eid for eid,_ in wanted if eid not in final]
print(json.dumps({'created':created,'missing':missing,'matched':{eid:final.get(eid) for eid,_ in wanted}}, ensure_ascii=False, indent=2))
ws.close()
if missing:
    raise SystemExit(2)
