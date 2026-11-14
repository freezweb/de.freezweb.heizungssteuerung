from datetime import datetime, timezone
from types import SimpleNamespace
import json
import pytest
from heizung.lib.sunex_circulation import SunexCirculation
from heizung.lib.mqtt_bridge import MqttBridge


def step(controller,t,inlet=20,outlet=20,**changes):
    now=1800000000+t
    data={'water_inlet_temperature':inlet,'water_outlet_temperature':outlet,
          'enabled':False,'compressor_running':False,'defrost':False,'pump_running':False}
    data.update(changes.pop('data',{}))
    payload={'at':datetime.fromtimestamp(now,timezone.utc).isoformat(),'data':data}
    args={'packet':(payload,now),'online':True,'connected':True,'request':None,'now':now,'monotonic':t}
    args.update(changes)
    return controller.update(**args)


def warm_off():
    c=SunexCirculation()
    assert step(c,0)['requested']
    assert not hold(c,1,180)['requested']
    return c


def hold(c,start,end,**changes):
    result=None
    for t in range(start,end+1):
        result=step(c,t,**changes)
    return result


def test_warm_and_off_after_continuous_startup_hold():
    c=SunexCirculation()
    assert step(c,0)['requested']
    hold(c,1,179)
    assert step(c,179.9)['requested']
    assert not step(c,180)['requested']


@pytest.mark.parametrize('key',['enabled','compressor_running','defrost','pump_running'])
def test_every_native_running_state_keeps_circulation(key):
    c=warm_off()
    assert step(c,200,data={key:True})['reason']=='SUNEX Betrieb'
    assert hold(c,201,379)['reason']=='Nachlauf'
    assert not step(c,380)['requested']


@pytest.mark.parametrize('temps',[(10,40),(40,10),(-2,20)])
def test_either_cold_sensor_starts_frost_and_three_minute_hold(temps):
    c=warm_off()
    assert step(c,200,*temps)['reason']=='Frostschutz'
    assert step(c,201,12,12)['frost_hold_remaining_s']==180
    assert hold(c,202,380,inlet=12,outlet=12)['requested']
    assert not step(c,381,12,12)['requested']


def test_dip_in_either_sensor_restarts_hold():
    c=warm_off()
    step(c,200,5,20)
    step(c,201,12,12)
    hold(c,202,369,inlet=12,outlet=12)
    assert step(c,370,12,11.9)['frost_hold_remaining_s'] is None
    assert step(c,371,12,12)['frost_hold_remaining_s']==180
    assert hold(c,372,550,inlet=12,outlet=12)['requested']
    assert not step(c,551,12,12)['requested']


@pytest.mark.parametrize('broken',[{'packet':None},{'online':False},{'connected':False},
    {'inlet':float('nan')},{'outlet':None},{'inlet':True},{'outlet':-999},
    {'data':{'enabled':'False'}},{'data':{'compressor_running':None}}])
def test_loss_or_invalid_data_forces_on_and_recovery_restarts_hold(broken):
    c=warm_off()
    assert step(c,200,**broken)['reason']=='Temperatur/Kommunikation fehlt'
    assert step(c,201)['requested']
    assert hold(c,202,380)['requested']
    assert not step(c,381)['requested']


def test_old_measurements_cannot_be_refreshed_by_reception_or_other_traffic():
    c=warm_off()
    payload={'at':datetime.fromtimestamp(1800000000,timezone.utc).isoformat(),
             'data':{'enabled':False,'compressor_running':False,'defrost':False,'pump_running':False,
                     'water_inlet_temperature':25,'water_outlet_temperature':25}}
    assert step(c,200,packet=(payload,1800000200))['requested']
    payload['at']=datetime.fromtimestamp(1800000900,timezone.utc).isoformat()
    assert step(c,200,packet=(payload,1800000200))['requested']


def test_warm_start_request_turns_on_before_heat_pump_then_expires():
    c=warm_off()
    request={'at':1800000200,'until':1800000245}
    assert step(c,200,request=request)['reason']=='SUNEX Startvorlauf'
    assert hold(c,201,245)['reason']=='Nachlauf'
    assert step(c,246,request=request)['reason']=='Nachlauf'
    hold(c,247,379)
    assert not step(c,380,request=request)['requested']


def test_warm_off_does_not_restart_above_on_threshold():
    c=warm_off()
    assert not step(c,200,10.1,11)['requested']
    assert step(c,201,10,11)['requested']
    assert step(c,500,11,11)['requested']


def test_controller_pause_cannot_count_as_continuous_hold():
    c=SunexCirculation()
    step(c,0,12,12)
    assert step(c,180,12,12)['frost_hold_remaining_s']==180
    assert not hold(c,181,360,inlet=12,outlet=12)['requested']


def test_missing_data_during_hold_resets_elapsed_time():
    c=SunexCirculation()
    hold(c,0,170,inlet=12,outlet=12)
    assert step(c,171,connected=False)['requested']
    assert step(c,172,12,12)['frost_hold_remaining_s']==180
    assert hold(c,173,351,inlet=12,outlet=12)['requested']
    assert not step(c,352,12,12)['requested']


def test_mqtt_inputs_are_dedicated_and_retained_start_is_ignored():
    bridge=MqttBridge({})
    def message(topic,payload,retain=False):
        bridge._on_message(None,None,SimpleNamespace(topic='heizung/nexus/'+topic,
            payload=json.dumps(payload).encode() if not isinstance(payload,str) else payload.encode(),retain=retain))
    message('state',{'at':'test','data':{}})
    assert bridge.sunex_packet[0]['at']=='test'
    message('availability','offline')
    assert bridge.sunex_online is False
    message('pump_start',{'at':1,'until':2},True)
    assert bridge.sunex_pump_start is None
    message('pump_start',{'at':1,'until':2})
    assert bridge.sunex_pump_start=={'at':1,'until':2}
    assert not bridge.drain_commands()
