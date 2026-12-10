"""Single Modbus owner and HA MQTT facade.

Runs beside the main controller. Does not import or restart its I/O runtime.
No command is retained or replayed. A write failure latches a manual-review
interlock across restarts. Original protection/control bits are preserved.
"""
from __future__ import annotations
import argparse
import asyncio
from dataclasses import asdict
from datetime import datetime, timezone
import json
import logging
import os
from pathlib import Path
import queue
import signal
import threading
import time
import yaml
import paho.mqtt.client as mqtt
from sunex_nexus_protocol import NexusTransport, decode, ProtocolError
from sunex_nexus_protocol.catalog import CATALOG, BY_ADDRESS
from sunex_nexus_protocol.registers import MODES, signed
from .lib.nexus_discovery import BASE, RETIRED_ENTITIES, entities
from .lib.nexus_start_guard import start_faults_clear

log = logging.getLogger(__name__)


class NexusService:
    def __init__(self, config):
        self.config=config
        self.state_path=Path(config['state_path'])
        self.state_path.parent.mkdir(parents=True,exist_ok=True)
        self.audit_path=self.state_path.with_suffix('.jsonl')
        self.last_write=0.0
        self.writes=[]
        self.write_interlock=False
        if self.state_path.exists():
            saved=json.loads(self.state_path.read_text())
            self.last_write=float(saved.get('last_write',0))
            self.writes=saved.get('writes',[])
            self.write_interlock=bool(saved.get('write_interlock',False))
            # Retire pool state without clearing the durable write-safety ledger.
            if 'settings' in saved or 'expected' in saved:self.save()
        self.commands=queue.Queue(maxsize=32)
        self.command_lock=threading.Lock()
        self.command_status={'pending':False, 'message':'Bereit'}
        self.connected=False
        self.republish=True
        self.stop=False
        self.raw={}
        self.data={}
        self.last_good=0
        self.last_command='Kein Befehl seit Dienststart'
        self.service_until=0
        self.circulation_status=None
        self.client=mqtt.Client(mqtt.CallbackAPIVersion.VERSION2,client_id='heizung-nexus-owner')
        broker=yaml.safe_load(Path(config['mqtt_config']).read_text())['broker']
        if broker.get('user'):self.client.username_pw_set(broker['user'],broker.get('passwort'))
        self.client.will_set(BASE+'/availability','offline',qos=1,retain=True)
        self.client.on_connect=self.on_connect
        self.client.on_disconnect=self.on_disconnect
        self.client.on_message=self.on_message
        self.client.connect_async(broker['host'],int(broker.get('port',1883)),30)
        self.transport=NexusTransport(config['host'],config['port'])

    def on_connect(self, client, userdata, flags, reason, properties):
        if reason.is_failure:return
        self.connected=True
        self.republish=True
        for topic in [BASE+'/command/+', BASE+'/circulation/state', 'homeassistant/status']:
            client.subscribe(topic,1)

    def on_disconnect(self, client, userdata, flags, reason, properties):
        self.connected=False

    def on_message(self, client, userdata, message):
        if len(message.payload)>4096:return
        try:payload=message.payload.decode('utf-8')
        except UnicodeDecodeError:return
        if message.topic==BASE+'/circulation/state':
            try:self.circulation_status=json.loads(payload)
            except (ValueError,TypeError):self.circulation_status=None
            return
        if message.topic.startswith(BASE+'/command/'):
            if message.retain:return
            key=message.topic.rsplit('/',1)[1]
            with self.command_lock:
                try:
                    self.commands.put_nowait((key,payload,time.time()))
                except queue.Full:
                    self.audit('command_rejected',key=key,reason='Befehlswarteschlange voll')
                    self.command_status={'pending':True, 'message':'Abgelehnt: Befehlswarteschlange voll'}
                else:
                    self.audit('command_received',key=key,payload=payload)
                    self.command_status={'pending':True, 'message':'Empfangen: '+key+' '+payload}
                self.publish(BASE+'/command_status',self.command_status)
        elif message.topic=='homeassistant/status':
            if payload=='online':self.republish=True

    def save(self):
        body={'schema_version':2,'last_write':self.last_write,
              'writes':self.writes,'write_interlock':self.write_interlock}
        temp=self.state_path.with_suffix('.new')
        with temp.open('w',encoding='utf-8') as f:
            json.dump(body,f); f.flush(); os.fsync(f.fileno())
        os.replace(temp,self.state_path)

    def audit(self, event, **details):
        with self.audit_path.open('a',encoding='utf-8') as f:
            f.write(json.dumps({'at':datetime.now(timezone.utc).isoformat(),'event':event,**details},default=str)+'\n')
            f.flush();os.fsync(f.fileno())

    def publish(self, topic, value, retain=False):
        payload=value if isinstance(value,str) else json.dumps(value,allow_nan=False)
        self.client.publish(topic,payload,qos=1,retain=retain)

    async def read(self):
        raw={}
        for start,count in ((0,120),(120,120),(240,31),(0x8000,43)):
            block=await self.transport.read(start,count)
            raw.update({start+i:v for i,v in enumerate(block.values)})
        self.raw=raw
        self.data=decode(raw)
        self.last_good=time.time()

    def service_allowed(self):
        return (self.service_until>time.time()
                and self.data.get('enabled') is False and self.data.get('compressor_running') is False
                and time.time()-self.last_good<30 and not self.write_interlock)

    async def write(self, operation, *args, **kwargs):
        if self.write_interlock:raise ValueError('Schreibsperre: unklarer vorheriger Schreibvorgang')
        self.writes=[t for t in self.writes if time.time()-t<86400]
        if len(self.writes)>=48:raise ValueError('Schreibbudget erschoepft')
        if time.time()-self.last_write<5:raise ValueError('Schreibabstand mindestens 5 Sekunden')
        self.audit('write_intent',operation=operation,args=args,kwargs=kwargs)
        # Persist intent before any packet: an unclean restart must not replay.
        self.write_interlock=True
        self.save()
        try:
            result=await getattr(self.transport,operation)(*args,**kwargs)
        except BaseException as exc:
            self.save()
            self.audit('write_unconfirmed',error=type(exc).__name__)
            raise
        self.write_interlock=False
        if result.changed:
            self.last_write=time.time()
            self.writes.append(self.last_write)
        self.save()
        self.audit('write_verified',**asdict(result))
        await self.read()
        return result

    async def command(self, key, payload, received):
        if key.startswith('pool_'):raise ValueError('Provisorische Poolregelung entfernt')
        if time.time()-received>15:raise ValueError('Befehl ist veraltet')
        if not self.connected or time.time()-self.last_good>30:raise ValueError('Keine frischen Busdaten')
        await self.read()
        if key=='service_edit':
            if payload not in ('ON','OFF'):raise ValueError('ON/OFF erwartet')
            if payload=='ON' and (self.data['enabled'] or self.data['compressor_running']):
                raise ValueError('Service nur bei ausgeschaltetem Geraet/Verdichter')
            self.service_until=time.time()+600 if payload=='ON' else 0
        elif key.startswith('r_'):
            address=int(key[2:],16)
            row=BY_ADDRESS[address]
            value=float(payload)
            if row['bounds']:
                observed=signed(self.raw[address]) if row['signed'] else self.raw[address]
                if not row['bounds'][0]<=observed<=row['bounds'][1]:
                    raise ValueError('Registerwert widerspricht Dokumentation: Schreibzugriff gesperrt')
            if row['access']=='setpoint':
                mode={143:'hot_water',144:'cooling',145:'heating'}[address]
                await self.write('set_setpoint',mode,value,expected=self.raw[address])
            elif row['access']=='service' and self.service_allowed():
                await self.write('change_parameter',address,value,expected=self.raw[address])
            else:raise ValueError('Servicebearbeitung gesperrt oder Register nicht beschreibbar')
        elif key=='mode':
            reverse={v:k for k,v in MODES.items()}
            await self.write('change_operating','mode',reverse[payload],expected=self.raw[4])
        elif key.startswith('control_'):
            field=key[8:]
            if payload not in ('ON','OFF'):raise ValueError('ON/OFF erwartet')
            if field=='enabled' and payload=='ON':
                if not start_faults_clear(self.data):raise ValueError('Fehler oder Stroemung fehlt')
                if self.config.get('external_circulation_required') is True:
                    await self.ensure_circulation()
                if not self.data['flow_switch_closed']:raise ValueError('Fehler oder Stroemung fehlt')
            address={'enabled':0,'silent':1,'powerful':1,'weather_compensation':1,'holiday':2}[field]
            await self.write('change_operating',field,int(payload=='ON'),expected=self.raw[address])
        else:raise ValueError('Unbekannter Befehl')
        self.last_command=key+' '+payload+': bestaetigt'
        self.audit('command_accepted',key=key,payload=payload)

    async def ensure_circulation(self):
        sent=time.time()
        self.publish(BASE+'/pump_start',{'at':sent,'until':sent+45})
        self.command_status={'pending':True,'message':'Warte auf Umwaelzpumpe und Durchfluss'}
        self.publish(BASE+'/command_status',self.command_status)
        deadline=time.monotonic()+15
        while time.monotonic()<deadline:
            status=self.circulation_status
            stamp=status.get('at') if isinstance(status,dict) else None
            if (type(stamp) in (int,float) and sent<=stamp<=time.time()
                    and time.time()-stamp<5 and status.get('on') is True
                    and status.get('pressure_ok') is True):
                await self.read()
                if not start_faults_clear(self.data):raise ValueError('SUNEX Fehler beim Startvorlauf')
                if self.data['flow_switch_closed'] is True:return
            await asyncio.sleep(.5)
        raise ValueError('Umwaelzpumpe/Druck/Durchfluss nicht bestaetigt; keine Freigabe geschrieben')

    async def process_command(self, command):
        key,payload,received=command
        try:
            if key!='service_edit':
                delay=max(0.0, 5-(time.time()-self.last_write))
                if delay:
                    with self.command_lock:
                        self.command_status={'pending':True, 'message':'Warte auf Schreibabstand: '+key}
                        self.publish(BASE+'/command_status',self.command_status)
                    await asyncio.sleep(delay)
            # Re-read and re-check freshness, flow, faults and write guards after waiting.
            await self.command(key,payload,received)
        except (ValueError,KeyError,ProtocolError,OSError) as exc:
            self.last_command='Abgelehnt: '+str(exc)
            self.audit('command_rejected',key=key,reason=str(exc))
        finally:
            with self.command_lock:
                pending=not self.commands.empty()
                self.command_status={'pending':pending, 'message':self.last_command[:250]}
                # Only device-confirmed state, never the requested switch position.
                self.publish(BASE+'/state',self.state())
                self.publish(BASE+'/command_status',self.command_status)

    def state(self):
        self.writes=[t for t in self.writes if time.time()-t<86400]
        controls={key:('ON' if self.raw.get(a,0)&mask else 'OFF') for key,a,mask in
                  [('enabled',0,1),('silent',1,32),('powerful',1,16),('weather_compensation',1,64),('holiday',2,2)]}
        return {'at':datetime.fromtimestamp(self.last_good,timezone.utc).isoformat(),
            'data':self.data,'registers':{str(r['address']):signed(self.raw[r['address']]) if r['signed'] else self.raw[r['address']]
                                         for r in CATALOG if r['address'] in self.raw},
            'controls':controls,'fault_text':', '.join(self.data.get('faults') or ()) or 'Keine gemeldeten Fehler',
            'last_command':self.last_command[:250],'writes_day':len(self.writes),
            'service_edit':'ON' if self.service_allowed() else 'OFF',
            'write_interlock':self.write_interlock}

    async def run(self):
        self.client.loop_start()
        try:
            while not self.stop:
                if not self.connected:
                    await asyncio.sleep(1);continue
                if self.republish:
                    self.republish=False
                    for component,key in RETIRED_ENTITIES:
                        self.publish('homeassistant/'+component+'/heizung_nexus_'+key+'/config','',True)
                    for component,key,payload in entities():
                        self.publish('homeassistant/'+component+'/heizung_nexus_'+key+'/config',payload,True)
                        await asyncio.sleep(.01)
                try:
                    await self.read()
                    while not self.commands.empty():
                        command=self.commands.get_nowait()
                        await self.process_command(command)
                    self.publish(BASE+'/state',self.state())
                    with self.command_lock:
                        self.publish(BASE+'/command_status',self.command_status)
                    self.publish(BASE+'/availability','online',True)
                    self.publish(BASE+'/service_available','online' if self.service_allowed() else 'offline',True)
                except (ProtocolError,ValueError,OSError) as exc:
                    self.publish(BASE+'/availability','offline',True)
                    log.warning('NEXUS cycle failed: %s',type(exc).__name__)
                for _ in range(10):
                    if self.stop or not self.commands.empty():break
                    await asyncio.sleep(1)
        finally:
            await self.transport.close()
            self.publish(BASE+'/availability','offline',True)
            self.client.disconnect();self.client.loop_stop()


def main():
    import fcntl
    parser=argparse.ArgumentParser()
    parser.add_argument('--config',required=True)
    args=parser.parse_args()
    logging.basicConfig(level=logging.INFO)
    config=json.loads(Path(args.config).read_text())
    lock=Path(config['state_path']).with_suffix('.lock')
    lock.parent.mkdir(parents=True,exist_ok=True)
    with lock.open('w') as fd:
        fcntl.flock(fd,fcntl.LOCK_EX|fcntl.LOCK_NB)
        async def runner():
            service=NexusService(config)
            for sig in (signal.SIGTERM,signal.SIGINT):
                signal.signal(sig,lambda *_:setattr(service,'stop',True))
            await service.run()
        asyncio.run(runner())


if __name__=='__main__':main()
