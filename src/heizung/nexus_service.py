"""Single Modbus owner, HA MQTT facade and temporary pool supervisor.

Runs beside the main controller. Does not import or restart its I/O runtime.
No command is retained or replayed. A write failure latches a manual-review
interlock across restarts. Original protection/control bits are preserved.
"""
from __future__ import annotations
import argparse
import asyncio
from dataclasses import asdict
from datetime import datetime, timezone
import fcntl
import json
import logging
import math
import os
from pathlib import Path
import queue
import signal
import time
import yaml
import paho.mqtt.client as mqtt
from sunex_nexus_protocol import NexusTransport, decode, ProtocolError
from sunex_nexus_protocol.catalog import CATALOG, BY_ADDRESS
from sunex_nexus_protocol.registers import MODES, signed
from .lib.nexus_discovery import BASE, entities
from .lib.nexus_pool import LIMITS, decide, validate_setting, oil_circuit_idle
from .lib.pool_storage import PoolStorageController

log = logging.getLogger(__name__)


class NexusService:
    def __init__(self, config):
        self.config=config
        self.state_path=Path(config['state_path'])
        self.state_path.parent.mkdir(parents=True,exist_ok=True)
        self.audit_path=self.state_path.with_suffix('.jsonl')
        self.settings={key:spec[3] for key,spec in LIMITS.items()}
        self.settings['enabled']=False
        self.expected=None
        self.last_write=0.0
        self.writes=[]
        self.write_interlock=False
        if self.state_path.exists():
            saved=json.loads(self.state_path.read_text())
            for key,value in saved.get('settings',{}).items():
                if key=='enabled':
                    if type(value) is not bool:raise ValueError('Invalid persisted enable')
                    self.settings[key]=value
                else:self.settings[key]=validate_setting(key,value)
            self.expected=saved.get('expected')
            self.last_write=float(saved.get('last_write',0))
            self.writes=saved.get('writes',[])
            self.write_interlock=bool(saved.get('write_interlock',False))
        self.commands=queue.Queue(maxsize=32)
        self.signals={}
        self.connected=False
        self.republish=True
        self.stop=False
        self.raw={}
        self.data={}
        self.last_good=0
        self.last_command='Kein Befehl seit Dienststart'
        self.reason='Start - warte auf frische Daten'
        self.service_until=0
        self.floor_controller=PoolStorageController()
        self.floor_demand=None
        self.floor_integral=0.0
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
        self.signals.clear()
        self.republish=True
        for topic in [BASE+'/command/+', 'homeassistant/status', 'heizung/status', 'heizung/heartbeat',
                      'heizung/freigabe/state', 'heizung/do/pumpe_pool/state',
                      'heizung/pool/heizung/aktiv',
                      'heizung/pool/temperatur/state']:
            client.subscribe(topic,1)

    def on_disconnect(self, client, userdata, flags, reason, properties):
        self.connected=False
        self.signals.clear()

    def on_message(self, client, userdata, message):
        if len(message.payload)>4096:return
        try:payload=message.payload.decode('utf-8')
        except UnicodeDecodeError:return
        if message.topic.startswith(BASE+'/command/'):
            if message.retain:return
            try:self.commands.put_nowait((message.topic.rsplit('/',1)[1],payload,time.time()))
            except queue.Full:log.warning('Command queue full; command rejected')
        elif message.topic=='homeassistant/status':
            if payload=='online':self.republish=True
        elif message.topic in ('heizung/heartbeat','heizung/pool/temperatur/state') and message.retain:
            return
        else:self.signals[message.topic]=(payload,time.time())

    def save(self):
        body={'settings':self.settings,'expected':self.expected,'last_write':self.last_write,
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

    def isolated(self):
        return oil_circuit_idle(self.signals,self.connected,time.time())

    def floor_sample(self):
        try:
            value,at=self.signals['heizung/pool/temperatur/state']
            parsed=float(value)
            if 0<=time.time()-at<=120 and math.isfinite(parsed) and 0<=parsed<=45:return parsed
        except (KeyError,TypeError,ValueError):pass
        return None

    async def read(self):
        raw={}
        for start,count in ((0,120),(120,120),(240,31),(0x8000,43)):
            block=await self.transport.read(start,count)
            raw.update({start+i:v for i,v in enumerate(block.values)})
        self.raw=raw
        self.data=decode(raw)
        self.last_good=time.time()

    def service_allowed(self):
        return (self.service_until>time.time() and not self.settings['enabled']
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
            self.settings['enabled']=False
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
        if time.time()-received>15:raise ValueError('Befehl ist veraltet')
        if not self.connected or time.time()-self.last_good>30:raise ValueError('Keine frischen Busdaten')
        await self.read()
        if key=='pool_enabled':
            if payload not in ('ON','OFF'):raise ValueError('ON/OFF erwartet')
            if payload=='ON':
                if self.floor_sample() is None:raise ValueError('Frischer Bodenfuehler fehlt')
                if self.write_interlock or not self.isolated():raise ValueError('Oelkreis nicht getrennt oder Schreibsperre')
                if self.data['mode']!='heating' or not self.data['enabled'] or self.data['faults']:
                    raise ValueError('Heizbetrieb muss am Geraet fehlerfrei freigegeben sein')
                if not self.data['flow_switch_closed'] or not self.data['pump_running']:raise ValueError('Stroemung fehlt')
                self.expected=self.raw[145]
                self.service_until=0
            self.settings['enabled']=payload=='ON'
            self.save()
        elif key=='service_edit':
            if payload not in ('ON','OFF'):raise ValueError('ON/OFF erwartet')
            if payload=='ON' and (self.data['enabled'] or self.data['compressor_running'] or self.settings['enabled']):
                raise ValueError('Service nur bei ausgeschaltetem Geraet/Verdichter und Poolregler')
            self.service_until=time.time()+600 if payload=='ON' else 0
        elif key.startswith('pool_'):
            setting=key[5:]
            value=validate_setting(setting,float(payload))
            self.settings[setting]=value
            self.save()
        elif key.startswith('r_'):
            address=int(key[2:],16)
            row=BY_ADDRESS[address]
            value=float(payload)
            if row['bounds']:
                observed=signed(self.raw[address]) if row['signed'] else self.raw[address]
                if not row['bounds'][0]<=observed<=row['bounds'][1]:
                    raise ValueError('Registerwert widerspricht Dokumentation: Schreibzugriff gesperrt')
            if row['access']=='setpoint':
                if self.settings['enabled'] and address==145:raise ValueError('Poolregler aktiv: Pool Zieltemperatur verwenden')
                mode={143:'hot_water',144:'cooling',145:'heating'}[address]
                await self.write('set_setpoint',mode,value,expected=self.raw[address])
            elif row['access']=='service' and self.service_allowed():
                await self.write('change_parameter',address,value,expected=self.raw[address])
            else:raise ValueError('Servicebearbeitung gesperrt oder Register nicht beschreibbar')
        elif key=='mode':
            if self.settings['enabled']:raise ValueError('Poolregler zuerst deaktivieren')
            reverse={v:k for k,v in MODES.items()}
            await self.write('change_operating','mode',reverse[payload],expected=self.raw[4])
        elif key.startswith('control_'):
            field=key[8:]
            if payload not in ('ON','OFF'):raise ValueError('ON/OFF erwartet')
            if self.settings['enabled']:
                if field=='enabled' and payload=='OFF':
                    self.settings['enabled']=False;self.save()
                else:raise ValueError('Poolregler zuerst deaktivieren')
            if field=='enabled' and payload=='ON':
                if self.data['faults'] or not self.data['flow_switch_closed']:raise ValueError('Fehler oder Stroemung fehlt')
            address={'enabled':0,'silent':1,'powerful':1,'weather_compensation':1,'holiday':2}[field]
            await self.write('change_operating',field,int(payload=='ON'),expected=self.raw[address])
        else:raise ValueError('Unbekannter Befehl')
        self.last_command=key+': bestaetigt'
        self.audit('command_accepted',key=key,payload=payload)

    async def regulate(self):
        now=time.time()
        self.writes=[t for t in self.writes if now-t<86400]
        if self.write_interlock:
            self.reason='Schreibsperre: manuelle Pruefung erforderlich'
            return
        floor=self.floor_sample()
        permitted=(self.settings['enabled'] and self.isolated() and now-self.last_good<30
                   and self.data.get('faults')==() and self.data.get('mode')=='heating'
                   and self.data.get('enabled') is True and not self.data.get('defrost')
                   and self.data.get('flow_switch_closed') and self.data.get('pump_running')
                   and self.raw.get(145)==self.expected
                   and isinstance(self.data.get('water_inlet_temperature'),(int,float))
                   and isinstance(self.data.get('water_outlet_temperature'),(int,float))
                   and self.data['water_inlet_temperature']<self.settings['water_limit_c']
                   and self.data['water_outlet_temperature']<self.settings['outlet_limit_c']-2)
        self.floor_controller.integral_time_s=self.settings['integral_time_s']
        demand=self.floor_controller.update(now_s=time.monotonic(),permitted=permitted,
            enabled=self.settings['enabled'],mode='Auto',actual_c=floor,
            target_c=self.settings['target_c'],maximum_c=max(self.settings['target_c'],self.settings['inlet_limit_c']),
            gain=self.settings['gain'],manual_target_c=self.raw.get(145,38))
        self.floor_demand=(min(demand.storage_target_c+self.settings['offset_c'],
                               self.settings['inlet_limit_c'],50) if demand.storage_target_c is not None else None)
        self.floor_integral=demand.integral_k
        decision=decide(self.settings,self.data,oil_isolated=self.isolated(),fresh=now-self.last_good<30,
                        current=self.raw.get(145),expected=self.expected,now=now,last_write=self.last_write,
                        writes_day=len(self.writes),floor_c=floor,floor_fresh=floor is not None,
                        demand_c=demand.storage_target_c)
        self.reason=decision.reason
        if decision.suspend:
            self.settings['enabled']=False;self.save()
        if decision.target is not None:
            result=await self.write('set_setpoint','heating',decision.target,expected=self.raw[145])
            self.expected=result.requested;self.save()
            self.last_command='Poolregler: '+str(result.requested)+' C bestaetigt'

    def state(self):
        liner=self.floor_sample()
        controls={key:('ON' if self.raw.get(a,0)&mask else 'OFF') for key,a,mask in
                  [('enabled',0,1),('silent',1,32),('powerful',1,16),('weather_compensation',1,64),('holiday',2,2)]}
        return {'at':datetime.fromtimestamp(self.last_good,timezone.utc).isoformat(),
            'data':self.data,'registers':{str(r['address']):signed(self.raw[r['address']]) if r['signed'] else self.raw[r['address']]
                                         for r in CATALOG if r['address'] in self.raw},
            'controls':controls,'fault_text':', '.join(self.data.get('faults') or ()) or 'Keine gemeldeten Fehler',
            'last_command':self.last_command[:250],'oil_isolated':self.isolated(),'writes_day':len(self.writes),
            'service_edit':'ON' if self.service_allowed() else 'OFF',
            'pool':{'enabled':'ON' if self.settings['enabled'] else 'OFF','reason':self.reason,
                    'settings':self.settings,'liner':liner,'demand_c':self.floor_demand,
                    'integral_k':self.floor_integral}, 'write_interlock':self.write_interlock}

    async def run(self):
        self.client.loop_start()
        try:
            while not self.stop:
                if not self.connected:
                    await asyncio.sleep(1);continue
                if self.republish:
                    self.republish=False
                    for component,key,payload in entities():
                        self.publish('homeassistant/'+component+'/heizung_nexus_'+key+'/config',payload,True)
                        await asyncio.sleep(.01)
                try:
                    await self.read()
                    while not self.commands.empty():
                        command=self.commands.get_nowait()
                        try:await self.command(*command)
                        except (ValueError,KeyError,ProtocolError) as exc:
                            self.last_command='Abgelehnt: '+str(exc)
                            self.audit('command_rejected',key=command[0],reason=str(exc))
                    await self.regulate()
                    self.publish(BASE+'/state',self.state())
                    self.publish(BASE+'/availability','online',True)
                    self.publish(BASE+'/service_available','online' if self.service_allowed() else 'offline',True)
                except (ProtocolError,ValueError,OSError) as exc:
                    self.publish(BASE+'/availability','offline',True)
                    self.reason='Kommunikation gestoert: letzter Geraetesollwert bleibt bestehen'
                    log.warning('NEXUS cycle failed: %s',type(exc).__name__)
                for _ in range(10):
                    if self.stop or not self.commands.empty():break
                    await asyncio.sleep(1)
        finally:
            await self.transport.close()
            self.publish(BASE+'/availability','offline',True)
            self.client.disconnect();self.client.loop_stop()


def main():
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
