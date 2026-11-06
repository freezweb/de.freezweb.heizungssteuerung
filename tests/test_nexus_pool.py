from heizung.lib.nexus_pool import LIMITS, decide, validate_setting
from heizung.lib.nexus_discovery import entities
import pytest


def base(**overrides):
    settings={k:v[3] for k,v in LIMITS.items()}
    settings['enabled']=True
    args={'settings':settings, 'live':{'faults':(), 'mode':'heating','enabled':True,
          'defrost':False,'flow_switch_closed':True,'pump_running':True,
          'water_inlet_temperature':32.,'water_outlet_temperature':42.},
          'oil_isolated':True,'fresh':True,'current':38,'expected':38,
          'floor_c':38.,'floor_fresh':True,
          'now':10000,'last_write':0,'writes_day':0}
    args.update(overrides)
    return args


def test_inlet_loop_does_not_raise_target_by_outlet_delta():
    d=decide(**base())
    assert d.target is None and 'Boden-PI' in d.reason


def test_setpoint_ramp_is_bounded():
    args=base(current=35,expected=35)
    assert decide(**args).target==36


def test_outlet_limit_reduces_inlet_target():
    args=base();args['live']['water_outlet_temperature']=49
    assert decide(**args).target==37


@pytest.mark.parametrize('flag',['oil_isolated','fresh'])
def test_missing_interlock_never_writes(flag):
    assert decide(**base(**{flag:False,'current':35,'expected':35})).target is None


def test_native_manual_change_suspends():
    assert decide(**base(current=37)).suspend


@pytest.mark.parametrize('key,value',[('defrost',True),('faults',('Er03',)),
    ('flow_switch_closed',False),('pump_running',False),('water_inlet_temperature',None),
    ('water_outlet_temperature',float('nan'))])
def test_invalid_or_busy_state_never_writes(key,value):
    args=base(current=35,expected=35);args['live'][key]=value
    assert decide(**args).target is None


def test_eeprom_pause_and_budget():
    assert decide(**base(current=35,expected=35,last_write=9990)).target is None
    assert decide(**base(current=35,expected=35,writes_day=24)).target is None


@pytest.mark.parametrize('value',[True,float('nan'),41,38.25,'38'])
def test_invalid_target_rejected(value):
    with pytest.raises(ValueError):validate_setting('target_c',value)


def test_full_catalog_and_command_contract():
    rows=entities()
    ids=[p['unique_id'] for _,_,p in rows]
    assert len(ids)==len(set(ids))
    registers=[row for row in rows if row[1].startswith('r_')]
    assert len(registers)==314
    assert all(p['retain'] is False for _,_,p in rows if 'command_topic' in p)
    assert all(p['expire_after']==45 for component,_,p in rows if component in ('sensor','binary_sensor'))
    assert not any('reset' in key for _,key,_ in rows)


def test_oil_gate_matches_live_schema_and_fails_closed():
    from heizung.lib.nexus_pool import oil_circuit_idle
    signals={'heizung/status':('online',100), 'heizung/heartbeat':('1',100),
        'heizung/freigabe/state':('{"senken":{"pool":false}}',100),
        'heizung/do/pumpe_pool/state':('0',100), 'heizung/pool/heizung/aktiv':('0',100)}
    assert oil_circuit_idle(signals,True,110)
    assert not oil_circuit_idle(signals,False,110)
    assert not oil_circuit_idle(signals,True,150)
    for key in signals:
        incomplete=signals.copy();incomplete.pop(key)
        assert not oil_circuit_idle(incomplete,True,110)
    signals['heizung/do/pumpe_pool/state']=('1',100)
    assert not oil_circuit_idle(signals,True,110)


def test_floor_drives_higher_target_than_pool_goal():
    args=base(floor_c=20)
    args['settings'].update(target_c=37.5,inlet_limit_c=50)
    args['live']['water_inlet_temperature']=37.5
    assert decide(**args).target==39


def test_half_degree_target_and_documented_maximum():
    assert validate_setting('target_c',37.5)==37.5
    assert validate_setting('inlet_limit_c',50)==50
    with pytest.raises(ValueError):validate_setting('inlet_limit_c',55)


@pytest.mark.parametrize('floor,fresh',[(None,False),(20,False),(float('nan'),True),(46,True),(True,True)])
def test_no_raise_without_valid_fresh_floor(floor,fresh):
    assert decide(**base(floor_c=floor,floor_fresh=fresh,current=35,expected=35)).target is None


def test_warm_water_still_bounds_cold_floor():
    args=base(floor_c=20);args['live']['water_inlet_temperature']=40
    args['settings']['inlet_limit_c']=50
    assert decide(**args).target==15


def test_floor_overshoot_releases_heat_demand():
    assert decide(**base(floor_c=38.5)).target==15


def test_existing_pi_saturates_without_integral_windup():
    from heizung.lib.pool_storage import PoolStorageController
    controller=PoolStorageController()
    for now in range(0,7200,30):
        state=controller.update(now_s=now,enabled=True,mode='Auto',actual_c=20,
            target_c=37.5,maximum_c=50,gain=2,manual_target_c=38)
        assert state.storage_target_c==50 and state.integral_k==0
