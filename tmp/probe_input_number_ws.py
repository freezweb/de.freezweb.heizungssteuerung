import json, os, sys
sys.path.insert(0, r"tmp\pylib")
import websocket
with open(os.path.join(os.environ['APPDATA'], 'Code', 'User', 'mcp.json'), encoding='utf-8') as f:
    token=json.load(f)['servers']['HomeAssistant']['headers']['Authorization'].replace('Bearer ','')
ws=websocket.create_connection('ws://10.1.20.2:8123/api/websocket', timeout=15)
ws.recv(); ws.send(json.dumps({'type':'auth','access_token':token})); ws.recv()
def req(msg):
    req.counter+=1; msg=dict(msg); msg['id']=req.counter
    ws.send(json.dumps(msg, ensure_ascii=False))
    while True:
        resp=json.loads(ws.recv())
        if resp.get('id')==msg['id']:
            return resp
req.counter=0
for msg in [
    {'type':'input_number/list'},
    {'type':'input_number/create','name':'Codex Probe Nachlauf Minuten','min':1,'max':60,'step':1,'mode':'box','unit_of_measurement':'min','icon':'mdi:timer-cog'},
]:
    r=req(msg)
    print(json.dumps(r, ensure_ascii=False)[:1200])
ws.close()
