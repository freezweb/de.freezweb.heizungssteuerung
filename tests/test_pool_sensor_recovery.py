from dataclasses import replace

import pytest

from heizung.lib.pool_storage_cycle import PoolStorageCycle
from heizung.lib.pool_valve import PoolValveController
from test_pool_storage_cycle import request


def running(**kwargs):
    cycle = PoolStorageCycle(**kwargs)
    cycle.apply(request(True), now_s=0)
    assert cycle.apply(request(True), now_s=120).active
    return cycle


def invalid():
    return request(False, temp_oben_c=None, reason='sensor_bw_oben_ungueltig')


def test_legacy_recovery_keeps_120_second_lockout():
    cycle = running()
    assert not cycle.apply(invalid(), now_s=121).active
    for now in range(122, 241):
        assert not cycle.apply(request(True), now_s=now).active
    assert cycle.apply(request(True), now_s=241).active


def test_valve_mode_requires_30_continuously_valid_seconds():
    cycle = running(sensor_recovery_s=30)
    assert not cycle.apply(invalid(), now_s=121).active
    for now in range(122, 152):
        state = cycle.apply(request(True), now_s=now)
        assert not state.active and state.reason == 'pool_wt_sensor_erholung'
    assert cycle.apply(request(True), now_s=152).active


def test_repeated_invalid_measurement_restarts_confirmation():
    cycle = running(sensor_recovery_s=30)
    cycle.apply(invalid(), now_s=121)
    for now in range(122, 150):
        assert not cycle.apply(request(True), now_s=now).active
    assert not cycle.apply(invalid(), now_s=150).active
    for now in range(151, 181):
        assert not cycle.apply(request(True), now_s=now).active
    assert cycle.apply(request(True), now_s=181).active


@pytest.mark.parametrize('block', ['pressure', 'disable', 'overtemperature', 'no_demand'])
def test_other_conditions_cancel_short_sensor_recovery(block):
    cycle = running(sensor_recovery_s=30)
    cycle.apply(invalid(), now_s=121)
    cycle.apply(request(True), now_s=122)
    state = request(True)
    if block == 'disable':
        state = replace(state, enabled=False, active=False, reason='freigabe_aus')
    elif block == 'overtemperature':
        state = replace(state, temp_oben_c=state.soll_c+2)
    elif block == 'no_demand':
        state = request(False)
    assert not cycle.apply(state, now_s=130, permitted=block != 'pressure').active
    for now in range(131, 241):
        assert not cycle.apply(request(True), now_s=now).active
    assert cycle.apply(request(True), now_s=241).active


def test_observed_one_second_sensor_loss_does_not_close_entire_valve():
    cycle = running(sensor_recovery_s=30)
    valve = PoolValveController()
    valve.position = 99.3
    valve.target = 100
    previous = {'open': False, 'close': False}
    for now in range(121, 153):
        raw = invalid() if now == 121 else request(True, temp_oben_c=25.4, soll_c=45)
        state = cycle.apply(raw, now_s=now)
        previous = valve.update(now=now, requested=state.active, permitted=True,
            outlet_c=raw.temp_oben_c, target_c=45,
            feedback_open=previous['open'], feedback_close=previous['close'])
        assert not (previous['open'] and previous['close'])
        assert previous['position_pct'] > 70
        if now < 152:
            assert not previous['pump']
    assert previous['pump'] and not previous['open'] and not previous['close']
    resumed = valve.update(now=153, requested=True, permitted=True,
        outlet_c=25.4, target_c=45, feedback_open=False, feedback_close=False)
    assert resumed['pump'] and resumed['open'] and not resumed['close']


def test_recovery_setting_cannot_remove_confirmation():
    cycle = running(sensor_recovery_s=0, start_confirm_s=0)
    cycle.apply(invalid(), now_s=121)
    assert not cycle.apply(request(True), now_s=122).active
    assert not cycle.apply(request(True), now_s=151).active
    assert cycle.apply(request(True), now_s=152).active
