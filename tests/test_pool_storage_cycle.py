from dataclasses import replace

import pytest

from heizung.lib.brauchwasser import BrauchwasserState
from heizung.lib.pool_storage_cycle import PoolStorageCycle


def request(active, **kwargs):
    s = BrauchwasserState(True, active, 37.0, None, 37.5, 1.0, 15.0, 36.5,
        'unter_einschaltschwelle' if active else 'soll_erreicht', 'gesamtwaermekreis')
    return replace(s, **kwargs)


def running():
    c = PoolStorageCycle(min_off_s=0)
    c.apply(request(True), now_s=0)
    assert c.apply(request(True), now_s=30).active
    return c


def test_short_start_requests_do_not_start():
    c = PoolStorageCycle(min_off_s=0)
    for now in range(0, 300, 10):
        assert not c.apply(request(now % 20 == 0), now_s=now).active
    assert not c.apply(request(True), now_s=300).active
    assert c.apply(request(True), now_s=330).active


def test_short_stop_requests_do_not_interrupt():
    c = running()
    assert c.apply(request(False), now_s=40).active
    assert c.apply(request(False), now_s=43).active
    assert c.apply(request(True), now_s=45).active
    assert c.apply(request(False), now_s=60).active
    assert c.apply(request(False), now_s=89).active
    assert not c.apply(request(False), now_s=90).active


def test_restart_lockout_and_startup():
    c = PoolStorageCycle()
    assert not c.apply(request(True), now_s=0).active
    assert not c.apply(request(True), now_s=119).active
    assert c.apply(request(True), now_s=120).active
    assert c.apply(request(False), now_s=130).active
    assert not c.apply(request(False), now_s=160).active
    assert not c.apply(request(True), now_s=163).active
    assert not c.apply(request(True), now_s=279).active
    assert c.apply(request(True), now_s=280).active


@pytest.mark.parametrize('reason', ['freigabe_aus', 'sensor_bw_oben_ungueltig',
    'pool_speicher_poolmesswert_fehlt', 'pool_speicher_aus'])
def test_fault_and_disable_are_immediate(reason):
    c = running()
    assert not c.apply(request(False, reason=reason), now_s=31).active


def test_safety_and_excess_temperature_are_immediate():
    c = running()
    assert not c.apply(request(True), now_s=31, permitted=False).active
    c = running()
    assert not c.apply(request(False, temp_oben_c=39.5), now_s=31).active


def test_invalid_storage_sensor_is_immediate():
    for value in (None, float('nan'), float('inf')):
        c = running()
        assert not c.apply(request(False, temp_oben_c=value), now_s=31).active


def test_reset_cancels_pending_and_restarts_lockout():
    c = running()
    c.min_off_s = 120
    c.reset(40)
    assert not c.apply(request(True), now_s=41).active
    assert not c.apply(request(True), now_s=159).active
    assert c.apply(request(True), now_s=160).active


def test_clock_rollback_stops_and_resets_start_confirmation():
    c = running()
    assert not c.apply(request(True), now_s=10).active
    assert not c.apply(request(True), now_s=39).active
    assert c.apply(request(True), now_s=40).active


@pytest.mark.parametrize('block', ['pressure', 'stb', 'failsafe', 'missing', 'Aus', 'freigabe'])
def test_routing_uses_confirmed_demand_but_stops_immediately_for_blocks(monkeypatch, block):
    from types import SimpleNamespace
    from test_oelbrenner_safety import _io_map, _TestConfig
    from heizung.__main__ import _compute_auto_outputs
    from heizung.lib.failsafe import FailsafeState
    from heizung.lib.freigaben import Freigaben
    from heizung.lib.iohw import HardwareSnapshot
    from heizung.lib.pool_storage import compute_pool_storage
    from heizung.lib.regler import ReglerParameter

    config = _TestConfig(_io_map(), {})
    regler = ReglerParameter(brauchwasser_hysterese_k=1)
    c = PoolStorageCycle()
    free = Freigaben(sources={'oelbrenner': True}, sinks={'brauchwasser': True})
    def run(now, temp=36, blocked=False):
        monkeypatch.setattr('time.monotonic', lambda: now)
        di = {'DI12': True, 'DI14': False, 'DI15': True}
        if blocked and block in {'pressure', 'stb'}:
            di['DI12' if block == 'pressure' else 'DI15'] = False
        if blocked and block == 'freigabe':
            free.sinks['brauchwasser'] = False
        control = compute_pool_storage(enabled=True, mode='Aus' if blocked and block == 'Aus' else 'Auto',
            actual_c=None if blocked and block == 'missing' else 34.75,
            target_c=35, maximum_c=55, gain=10, manual_target_c=55)
        return _compute_auto_outputs(config, SimpleNamespace(demands={}, pv={}),
            HardwareSnapshot(di=di, rtd={'RTD01': 40, 'RTD03': temp}),
            FailsafeState(blocked and block == 'failsafe', (), None), free, regler,
            c.active, False, 0, False, False, pool_storage_state=control, pool_storage_cycle=c)

    result = run(0)
    assert not result[1].active and not result[3]['DO02']
    result = run(120)
    assert result[1].active and result[3]['DO02']
    result = run(121, temp=37.9)
    assert result[1].active and result[3]['DO02']
    result = run(122, temp=37.9, blocked=True)
    assert not result[1].active and not result[3]['DO02']


def test_real_sollwert_flicker_does_not_start_a_cold_cycle():
    c = PoolStorageCycle(min_off_s=0)
    # 0.0625 K pool quantization becomes about 0.6 K in the storage target.
    for now, target in [(0,37.5),(10,38.1),(15,37.5),(30,38.1),(35,37.5),(55,38.1),(60,37.5)]:
        raw = request(37.0 <= target - 1, soll_c=target, einschalt_c=target-1)
        assert not c.apply(raw, now_s=now).active
