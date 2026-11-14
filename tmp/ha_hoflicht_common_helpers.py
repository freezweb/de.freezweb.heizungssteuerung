import json, os, sys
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
            return resp
req.counter=0
# create common input_boolean if missing
ib_list=req({'type':'input_boolean/list'})
if not ib_list.get('success'):
    raise RuntimeError(ib_list)
ids={x['id'] for x in ib_list['result']}
created=[]
if 'hoflicht_bewegungsmelder_freigabe' not in ids:
    r=req({'type':'input_boolean/create','name':'Hoflicht Bewegungsmelder Freigabe','icon':'mdi:motion-sensor'})
    if not r.get('success'):
        raise RuntimeError(r)
    created.append(r.get('result'))
# create common timer if missing
t_list=req({'type':'timer/list'})
if not t_list.get('success'):
    raise RuntimeError(t_list)
timers={x['id'] for x in t_list['result']}
if 'hoflicht_bewegungsmelder_nachlauf' not in timers:
    r=req({'type':'timer/create','name':'Hoflicht Bewegungsmelder Nachlauf','duration':'0:05:00','restore':False})
    if not r.get('success'):
        raise RuntimeError(r)
    created.append(r.get('result'))
# delete old individual helper toggles if command exists; ignore if not supported or still referenced stale
for old in ['hoflicht_mull_bewegungsmelder_freigabe','hoflicht_heizung_bewegungsmelder_freigabe','hoflicht_gemuse_bewegungsmelder_freigabe']:
    if old in ids:
        r=req({'type':'input_boolean/delete','id':old})
        created.append({'delete_try': old, 'success': r.get('success'), 'error': r.get('error')})
print(json.dumps({'created_or_changed':created}, ensure_ascii=False, indent=2))
ws.close()
