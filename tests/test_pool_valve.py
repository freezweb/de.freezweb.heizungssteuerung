import math
import pytest
from heizung.lib.pool_valve import PoolValveController


def tick(c, now, previous=None, **overrides):
    args=dict(now=now, requested=True, permitted=True, outlet_c=25., target_c=45.,
              feedback_open=bool(previous and previous['open']), feedback_close=bool(previous and previous['close']))
    args.update(overrides)
    result=c.update(**args)
    assert not (result['open'] and result['close'])
    if result['pump']:
        assert result['referenced'] and result['position_pct'] >= 5
    return result


def home(c):
    last=None
    for now in range(131):
        last=tick(c,now,last)
        assert not last['pump']
    assert last['referenced'] and last['position_pct']==0
    return last


def test_start_homes_closed_with_pump_off():
    c=PoolValveController();last=home(c)
    assert last['reason']=='referenz_geschlossen'
    for now in range(131,280):last=tick(c,now,last)
    assert last['pump'] and last['position_pct']>20


@pytest.mark.parametrize('bad',[None,math.nan,math.inf,-1,91])
def test_bad_outlet_closes_and_stops_pump(bad):
    c=PoolValveController();last=home(c)
    for now in range(131,200):last=tick(c,now,last)
    last=tick(c,200,last,outlet_c=bad)
    assert not last['pump'] and not last['open'] and last['target_pct']==0


@pytest.mark.parametrize('override',[{'permitted':False},{'requested':False},{'outlet_c':47.}, {'target_c':None}])
def test_safety_overrides_heat_and_manual(override):
    c=PoolValveController();last=home(c)
    for now in range(131,200):last=tick(c,now,last)
    last=tick(c,200,last,manual_target=100,**override)
    assert not last['pump'] and last['target_pct']==0


def test_direction_reversal_stops_first():
    c=PoolValveController();last=home(c)
    for now in range(131,135):last=tick(c,now,last)
    assert last['open']
    a=tick(c,135,last,requested=False)
    assert not a['open'] and not a['close'] and not a['pump']
    b=tick(c,136,a,requested=False)
    assert b['close']


def test_gap_invalidates_position_and_rehomes():
    c=PoolValveController();last=home(c)
    result=tick(c,150,last)
    assert result['position_pct'] is None and not result['pump']
    result=tick(c,151,result)
    assert result['close'] and not result['pump']


def test_feedback_fault_latches():
    c=PoolValveController()
    result=tick(c,0,feedback_open=True,feedback_close=True)
    assert result['fault']=='beide_richtungen_aktiv' and not result['pump']
    result=tick(c,1,result)
    assert result['fault'] and not result['close']


def test_homing_missing_movement_times_out():
    c=PoolValveController()
    for now in range(170):result=tick(c,now,feedback_open=False,feedback_close=False)
    assert result['fault'] and not result['open'] and not result['close']


def test_manual_position_still_needs_open_valve_for_pump():
    c=PoolValveController();last=home(c)
    last=tick(c,131,last,manual_target=50)
    assert not last['pump']
    for now in range(132,200):last=tick(c,now,last,manual_target=50)
    assert 49 <= last['position_pct'] <= 51 and last['pump']
    last=tick(c,200,last,manual_target=0)
    assert not last['pump']


def test_temperature_near_target_does_not_chatter():
    c=PoolValveController();last=home(c)
    for now in range(131,200):last=tick(c,now,last,manual_target=50)
    for now in range(200,260):
        last=tick(c,now,last,outlet_c=44.9 if now%2 else 45.1)
        assert not last['open'] and not last['close'] and last['pump']
