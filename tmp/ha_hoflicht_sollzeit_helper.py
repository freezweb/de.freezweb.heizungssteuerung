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
changes=[]
nums={x['id']: x for x in req({'type':'input_number/list'})['result']}
if 'codex_probe_nachlauf_minuten' in nums:
    for key in ['input_number_id','id']:
        r=req({'type':'input_number/delete', key:'codex_probe_nachlauf_minuten'})
        changes.append({'delete_probe_with':key,'success':r.get('success'),'error':r.get('error')})
        if r.get('success'): break
nums={x['id']: x for x in req({'type':'input_number/list'})['result']}
if 'hoflicht_bewegungsmelder_nachlauf_minuten' not in nums:
    r=req({'type':'input_number/create','name':'Hoflicht Nachlauf Sollzeit','min':1,'max':60,'step':1,'mode':'box','unit_of_measurement':'min','icon':'mdi:timer-cog'})
    changes.append({'create_sollzeit':r})
# cleanup old individual Freigaben if not needed anymore
bools={x['id']: x for x in req({'type':'input_boolean/list'})['result']}
for old in ['hoflicht_mull_bewegungsmelder_freigabe','hoflicht_heizung_bewegungsmelder_freigabe','hoflicht_gemuse_bewegungsmelder_freigabe']:
    if old in bools:
        for key in ['input_boolean_id','id']:
            r=req({'type':'input_boolean/delete', key:old})
            changes.append({'delete_old_boolean':old,'with':key,'success':r.get('success'),'error':r.get('error')})
            if r.get('success'): break
print(json.dumps(changes, ensure_ascii=False, indent=2))
ws.close()
