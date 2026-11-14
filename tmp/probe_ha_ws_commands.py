import json, os, sys
sys.path.insert(0, r"tmp\pylib")
import websocket
with open(os.path.join(os.environ['APPDATA'], 'Code', 'User', 'mcp.json'), encoding='utf-8') as f:
    token=json.load(f)['servers']['HomeAssistant']['headers']['Authorization'].replace('Bearer ','')
ws=websocket.create_connection('ws://10.1.20.2:8123/api/websocket', timeout=15)
print(ws.recv())
ws.send(json.dumps({'type':'auth','access_token':token}))
print(ws.recv())
cmds=['input_boolean/list','input_boolean/create','timer/list','automation/config/list','automation/list','config/automation/list','lovelace/config']
for i,typ in enumerate(cmds,1):
    msg={'id':i,'type':typ}
    if typ=='lovelace/config': msg['url_path']='dashboard-og'
    ws.send(json.dumps(msg))
    while True:
        resp=json.loads(ws.recv())
        if resp.get('id')==i:
            out=json.dumps(resp, ensure_ascii=False)[:1000]
            print('\nTYPE',typ,'=>',out)
            break
ws.close()
