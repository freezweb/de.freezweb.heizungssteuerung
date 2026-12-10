from types import SimpleNamespace

import pytest

from heizung.lib.house_priority import HousePriorityController, apply_pool_priority
from heizung.lib.plant_observer import PlantTelemetry, ROOMS, ROOM_WINDOWS
from heizung.lib.mqtt_bridge import Demand
from heizung.lib.freigaben import Freigaben
from heizung.lib.pool_storage import compute_pool_storage
from heizung.lib.pool_heating import PoolHeatingState


def inputs(t=0, error=0, supply=40, pool=26, outlet=30, **changes):
    samples = {}
    for room in ROOMS:
        for suffix, value in [('temperatur',21-error),('soll',21),('regler_pct',30),('ventil_1',30)]:
            samples[room+'_'+suffix] = {'value':value,'observed_at':10000+t,'source':'test'}
    for key in ROOM_WINDOWS.values():
        samples[key] = {'value':0,'observed_at':10000+t,'source':'test'}
    return dict(enabled=True, telemetry=PlantTelemetry(10000+t,10000+t,samples), connected=True,
        demands={k:Demand(True,40) for k in ('fbh_eg','hk_backup')},
        releases=Freigaben({}, {'fbh_eg':True,'hk_backup':True}),
        local={'fbh_eg_vl':supply,'hk_backup_vl':supply},pool_c=pool,outlet_c=outlet,
        now=10000+t,monotonic=t) | changes


def tick(c, start, stop, **kwargs):
    for t in range(start,stop+1,10):
        result=c.update(**inputs(t,**kwargs))
    return result


def test_startup_blocks_and_requires_one_continuous_healthy_minute():
    c=HousePriorityController()
    assert not tick(c,0,50)['comfort_allowed']
    assert tick(c,60,60)['comfort_allowed']


def test_new_shortage_requires_two_minutes():
    c=HousePriorityController()
    tick(c,0,600)
    assert tick(c,610,720,supply=36.9)['comfort_allowed']
    assert not tick(c,730,730,supply=36.9)['comfort_allowed']


@pytest.mark.parametrize('error', [.7, .8, 5])
def test_room_deficit_alone_cannot_starve_pool_with_adequate_supply(error):
    c=HousePriorityController()
    result=tick(c,0,600,error=error)
    assert result['comfort_allowed'] and not result['shortages']
    assert 'eg_flur_untertemperatur' in result['room_deficits']
    assert result['circuits']['fbh_eg']['deficit_k']==0


def test_recovery_hysteresis_and_timer_reset():
    c=HousePriorityController()
    tick(c,0,120,supply=36)
    assert not tick(c,130,170)['comfort_allowed']
    assert not tick(c,180,180,supply=38.9)['comfort_allowed']
    assert not tick(c,190,240)['comfort_allowed']
    assert tick(c,250,250)['comfort_allowed']


def test_short_supply_dip_after_release_does_not_toggle_pool():
    c = HousePriorityController()
    assert tick(c,0,60)['comfort_allowed']
    assert tick(c,70,170,supply=36.9)['comfort_allowed']
    assert tick(c,180,180,supply=38)['comfort_allowed']
    assert tick(c,190,300,supply=36.9)['comfort_allowed']
    assert not tick(c,310,310,supply=36.9)['comfort_allowed']


def test_supply_margin_holds_release_but_cannot_unlock_blocked_pool():
    c = HousePriorityController()
    assert not tick(c,0,120,supply=38)['comfort_allowed']
    assert tick(c,130,190)['comfort_allowed']
    assert tick(c,200,800,supply=38)['comfort_allowed']


@pytest.mark.parametrize('changes',[{'telemetry':None},{'connected':False}])
def test_missing_house_data_immediately_blocks_comfort_but_retains_frost(changes):
    c=HousePriorityController()
    tick(c,0,600)
    result=c.update(**inputs(610,pool=6,**changes))
    assert not result['comfort_allowed'] and result['reason']=='hausdaten_fehlen'
    assert result['frost_active']


def test_expired_replayed_packet_not_healthy():
    c=HousePriorityController()
    tick(c,0,600)
    old=inputs(0)['telemetry']
    assert not c.update(**inputs(610,telemetry=old))['comfort_allowed']


def test_unknown_room_does_not_count_as_healthy():
    c=HousePriorityController()
    args=inputs()
    del args['telemetry'].samples['eg_bad_temperatur']
    result=c.update(**args)
    assert 'eg_bad' in result['missing'] and not result['comfort_allowed']


def test_open_window_ignores_stuck_comfort_target_and_missing_room_measurement():
    args = inputs()
    samples = args['telemetry'].samples
    samples['og_schlafzimmer_fenster_offen']['value'] = 1
    samples['og_schlafzimmer_ventil_1']['value'] = 93
    del samples['og_schlafzimmer_temperatur']
    result = HousePriorityController(recover_s=0).update(**args)
    assert result['comfort_allowed']
    assert result['rooms']['og_schlafzimmer'] == {'ignored':'fenster_offen','window_open':True}


def test_closed_window_restores_bedroom_priority_without_changing_target():
    args = inputs()
    args['telemetry'].samples['og_schlafzimmer_temperatur']['value'] = 20.3
    args['local']['hk_backup_vl'] = 36.9
    result = HousePriorityController(recover_s=0, enter_s=0).update(**args)
    assert 'og_schlafzimmer_untertemperatur' in result['room_deficits']
    assert 'hk_backup_vorlaufdefizit' in result['shortages']
    assert not result['comfort_allowed']
    assert args['telemetry'].samples['og_schlafzimmer_soll']['value'] == 21


@pytest.mark.parametrize('value', [None, .5, float('nan')])
def test_unknown_window_does_not_silently_ignore_a_room(value):
    args = inputs()
    if value is None:
        del args['telemetry'].samples['og_schlafzimmer_fenster_offen']
    else:
        args['telemetry'].samples['og_schlafzimmer_fenster_offen']['value'] = value
    result = HousePriorityController(recover_s=0).update(**args)
    assert not result['comfort_allowed']
    assert 'og_schlafzimmer_fenster_offen' in result['missing']


def test_open_window_does_not_hide_other_rooms_or_pool_frost():
    args = inputs(error=1, supply=36.9, pool=6)
    args['telemetry'].samples['og_schlafzimmer_fenster_offen']['value'] = 1
    result = HousePriorityController().update(**args)
    assert 'fbh_eg_vorlaufdefizit' in result['shortages']
    assert 'eg_flur_untertemperatur' in result['room_deficits']
    assert 'og_schlafzimmer_untertemperatur' not in result['room_deficits']
    assert result['frost_active'] and not result['comfort_allowed']


def test_open_bedroom_is_not_the_only_requester_for_cold_og_circuit():
    args = inputs(supply=36)
    samples = args['telemetry'].samples
    for room in ROOMS:
        samples[room+'_regler_pct']['value'] = 0
        samples[room+'_ventil_1']['value'] = 0
    samples['og_schlafzimmer_ventil_1']['value'] = 93
    samples['og_schlafzimmer_fenster_offen']['value'] = 1
    result = HousePriorityController(recover_s=0).update(**args)
    assert result['comfort_allowed']
    assert not result['circuits']['hk_backup']['requesting']


@pytest.mark.parametrize('supply,allowed', [(39,True),(38.99,False)])
def test_recovery_boundary_uses_supply_not_room_error(supply,allowed):
    result=tick(HousePriorityController(),0,600,error=.8,supply=supply)
    assert result['comfort_allowed'] is allowed


def test_disabled_circuits_and_setbacks_do_not_request_priority():
    c=HousePriorityController(recover_s=0)
    args=inputs(error=3,supply=20)
    args['releases']=Freigaben({}, {'fbh_eg':False,'hk_backup':False})
    assert c.update(**args)['comfort_allowed']
    args=inputs(10,error=3)
    for room in ROOMS:
        args['telemetry'].samples[room+'_soll']['value']=5
    assert c.update(**args)['comfort_allowed']


@pytest.mark.parametrize('pool,outlet',[(7,30),(26,7),(4,4)])
def test_either_cold_sensor_requests_frost(pool,outlet):
    result=HousePriorityController().update(**inputs(pool=pool,outlet=outlet))
    assert result['frost_active'] and not result['comfort_allowed']


def test_frost_off_requires_both_warm_for_three_minutes():
    c=HousePriorityController()
    c.update(**inputs(pool=6))
    assert tick(c,10,180,pool=10,outlet=10)['frost_active']
    assert not tick(c,190,190,pool=10,outlet=10)['frost_active']


def test_frost_warm_timer_resets_on_dip():
    c=HousePriorityController()
    c.update(**inputs(pool=6))
    tick(c,10,180,pool=10,outlet=10)
    tick(c,190,190,pool=9,outlet=10)
    assert tick(c,200,370,pool=10,outlet=10)['frost_active']
    assert not tick(c,380,380,pool=10,outlet=10)['frost_active']


@pytest.mark.parametrize('bad',[None,float('nan'),float('inf'),-1,99,True])
def test_bad_pool_sensor_keeps_existing_sensor_lock(bad):
    result=HousePriorityController().update(**inputs(pool=bad,outlet=6))
    assert result['frost_sensor_fault'] and not result['frost_active']


@pytest.mark.parametrize('bad',[None,float('nan'),float('inf'),-1,99,True])
def test_bad_outlet_keeps_existing_sensor_lock(bad):
    result=HousePriorityController().update(**inputs(pool=6,outlet=bad))
    assert result['frost_sensor_fault'] and not result['frost_active']


@pytest.mark.parametrize('t',[500,1000])
def test_clock_jump_returns_to_blocked_startup(t):
    c=HousePriorityController()
    tick(c,0,600)
    assert not c.update(**inputs(t))['comfort_allowed']


def storage(mode='Auto'):
    return compute_pool_storage(enabled=True,mode=mode,actual_c=26,target_c=36.5,
                                maximum_c=45,gain=15,manual_target_c=50)


def heating():
    return PoolHeatingState(True,True,36.5,26,45,10.5,'heizen')


def test_priority_removes_both_comfort_paths_without_changing_requested_target():
    decision=HousePriorityController().update(**inputs(error=2))
    s,h=apply_pool_priority(storage(),heating(),decision)
    assert not s.allowed and s.storage_target_c is None
    assert not h.active and h.vl_soll_c is None
    assert s.target_c==36.5 and h.target_c==36.5


def test_frost_only_limits_wt_target_and_never_enables_legacy_path():
    decision=HousePriorityController().update(**inputs(pool=6))
    s,h=apply_pool_priority(storage(),heating(),decision)
    assert s.allowed and s.storage_target_c==15 and s.integral_k==0
    assert not h.active


def test_disabled_feature_leaves_existing_logic_identical():
    s,h=storage(),heating()
    d=HousePriorityController().update(**inputs(enabled=False))
    assert apply_pool_priority(s,h,d)==(s,h)


@pytest.mark.parametrize(
    "pool,outlet,permitted,enabled,expected,reason",
    [
        (6, 8, True, True, True, "frostschutz_aktiv"),
        (8, 6, True, True, True, "frostschutz_aktiv"),
        (12, 12, True, True, False, "frostschutz_wartet"),
        (6, None, True, True, False, "frostmesswert_fehlt"),
        (6, 8, False, True, False, "frostschutz_gesperrt"),
        (6, 8, True, False, False, "frostschutz_gesperrt"),
    ],
)
def test_explicit_frost_mode_never_uses_comfort_branch(
    pool, outlet, permitted, enabled, expected, reason,
):
    frost = inputs(pool=pool, outlet=outlet, enabled=enabled)
    decision = HousePriorityController().update(**frost)
    decision["comfort_allowed"] = True
    result, legacy = apply_pool_priority(
        storage("Frostschutz"), heating(), decision, frost_permitted=permitted,
    )
    assert result.allowed is expected
    assert result.storage_target_c == (15.0 if expected else None)
    assert result.reason == reason
    assert result.target_c == 36.5
    assert not legacy.active and legacy.vl_soll_c is None


def test_explicit_off_blocks_both_paths_even_at_frost_temperature():
    decision = HousePriorityController().update(**inputs(pool=6))
    result, legacy = apply_pool_priority(storage("Aus"), heating(), decision, frost_permitted=True)
    assert not result.allowed and not legacy.active and legacy.vl_soll_c is None


def test_priority_blocks_even_manual_pump_request_on_physical_output(tmp_path):
    from test_pool_valve_outputs import setup
    from heizung.__main__ import _pool_valve_outputs
    from heizung.lib.pool_valve import PoolValveController
    from heizung.lib.iohw import HardwareSnapshot
    cfg,hand,_,mqtt=setup(tmp_path)
    hand.set_hand('DO02',True,now_ts=100)
    c=PoolValveController();c.position=50;c.target=50
    s,_=apply_pool_priority(storage(),heating(),HousePriorityController().update(**inputs()))
    snap=HardwareSnapshot(di={'DI12':True},rtd={'RTD03':26},do={'DO12':False,'DO13':False})
    output=_pool_valve_outputs(cfg,c,hand,snap,{'DO02':True},{},s,SimpleNamespace(active=False),100,0,mqtt)
    assert not output['DO02'] and not output['DO12']


@pytest.mark.parametrize('pressure',[False,None])
def test_frost_never_bypasses_pressure_safety(tmp_path,pressure):
    from test_pool_valve_outputs import setup
    from heizung.__main__ import _pool_valve_outputs
    from heizung.lib.pool_valve import PoolValveController
    from heizung.lib.iohw import HardwareSnapshot
    cfg,hand,_,mqtt=setup(tmp_path)
    c=PoolValveController();c.position=50;c.target=50
    s,_=apply_pool_priority(storage(),heating(),HousePriorityController().update(**inputs(pool=6)))
    snap=HardwareSnapshot(di={'DI12':pressure},rtd={'RTD03':6},do={'DO12':False,'DO13':False})
    output=_pool_valve_outputs(cfg,c,hand,snap,{'DO02':True},{},s,SimpleNamespace(active=False),100,0,mqtt)
    assert not output['DO02'] and not output['DO12']


@pytest.mark.parametrize('failsafe,manual_off,expected',[(False,False,True),(True,False,False),(False,True,False)])
def test_frost_physical_pump_respects_failsafe_and_manual_off(tmp_path,failsafe,manual_off,expected):
    from test_pool_valve_outputs import setup
    from heizung.__main__ import _pool_valve_outputs
    from heizung.lib.pool_valve import PoolValveController
    from heizung.lib.iohw import HardwareSnapshot
    cfg,hand,_,mqtt=setup(tmp_path)
    if manual_off:
        hand.set_hand('DO02',False,now_ts=100)
    c=PoolValveController();c.position=50;c.target=50
    s,_=apply_pool_priority(storage(),heating(),HousePriorityController().update(**inputs(pool=6,outlet=6)))
    snap=HardwareSnapshot(di={'DI12':True},rtd={'RTD03':6},do={'DO12':False,'DO13':False})
    output=_pool_valve_outputs(cfg,c,hand,snap,{'DO02':True},{},s,SimpleNamespace(active=failsafe),100,0,mqtt)
    assert output['DO02'] is expected


@pytest.mark.parametrize('frost,release,expected',[(False,True,False),(True,True,True),(True,False,False)])
def test_priority_reaches_inner_thermostat_and_source_routing(frost,release,expected):
    from test_oelbrenner_safety import _io_map, _TestConfig
    from heizung.__main__ import _compute_auto_outputs
    from heizung.lib.iohw import HardwareSnapshot
    from heizung.lib.failsafe import FailsafeState
    from heizung.lib.regler import ReglerParameter
    config=_TestConfig(_io_map(),{'brauchwasser':{'kessel_reserve_k':15}})
    mqtt=SimpleNamespace(demands={},pv={})
    releases=Freigaben(sources={'oelbrenner':True},sinks={'brauchwasser':release})
    s,_=apply_pool_priority(storage(),heating(),HousePriorityController().update(**inputs(pool=6 if frost else 26)))
    result=_compute_auto_outputs(config,mqtt,HardwareSnapshot(rtd={'RTD01':40,'RTD03':6}),
        FailsafeState(False,(),None),releases,ReglerParameter(),False,False,0,False,False,pool_storage_state=s)
    assert result[1].active is expected
    if expected:
        assert result[1].soll_c==15
        assert result[0].vl_soll==30
