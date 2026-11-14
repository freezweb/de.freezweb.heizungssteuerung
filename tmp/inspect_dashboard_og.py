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
views=[{'title':v.get('title'), 'path':v.get('path'), 'type':v.get('type'), 'sections':len(v.get('sections',[])), 'cards':len(v.get('cards',[]))} for v in cfg.get('views',[])]
print(json.dumps(views, ensure_ascii=False, indent=2))
ws.close()
