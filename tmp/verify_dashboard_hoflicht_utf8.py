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
            if not resp.get('success'):
                raise RuntimeError(resp.get('error'))
            return resp['result']
req.counter=0
cfg=req({'type':'lovelace/config','url_path':'dashboard-og'})
view=next(v for v in cfg['views'] if v.get('path')=='garage')
section=next(s for s in view['sections'] if s.get('_freezweb_marker')=='hoflicht_bewegungsmelder_freigaben')
print(json.dumps({'heading': section['cards'][0]['heading'], 'names':[c.get('name') for c in section['cards'] if c.get('name')]}, ensure_ascii=False, indent=2))
ws.close()
