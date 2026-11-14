import pytest

from heizung.lib.brunnen_entlueftung import BrunnenEntlueftung
from heizung.lib.state import StateStore


def step(control, now, **changes):
    values = dict(now=now, pressure=0.9, flow=0.0, speed=100, allowed=True, locked=False)
    values.update(changes)
    return control.update(**values)


def test_replay_irrigation_recovery_closes_after_stable_one_bar():
    c = BrunnenEntlueftung()
    assert not step(c, 0).valve_open
    assert step(c, 15).event == "start"
    # Opening initially releases pressure and some water, then expels the air.
    assert step(c, 27, pressure=0.14, flow=16).valve_open
    assert step(c, 41, pressure=1.53, flow=14).valve_open
    assert step(c, 43, pressure=1.82, flow=35).valve_open
    result = step(c, 44, pressure=1.88, flow=35)
    assert result.event == "ok"
    assert not result.valve_open
    assert not step(c, 50).valve_open


def test_pressure_spike_does_not_end_purge():
    c = BrunnenEntlueftung()
    step(c, 0)
    step(c, 15)
    step(c, 20, pressure=1.1)
    step(c, 22, pressure=0.9)
    assert step(c, 24, pressure=1.2).valve_open
    assert step(c, 27, pressure=1.2).event == "ok"


@pytest.mark.parametrize("change", [dict(allowed=False), dict(locked=True),
                                  dict(pressure=None), dict(pressure=float('nan'))])
def test_abort_closes_on_manual_mode_communications_or_invalid_sensor(change):
    c = BrunnenEntlueftung()
    step(c, 0)
    step(c, 15)
    result = step(c, 16, **change)
    assert result.failed and not result.valve_open


def test_timeout_does_not_extend_when_some_flow_returns():
    c = BrunnenEntlueftung()
    step(c, 0)
    step(c, 15)
    assert step(c, 74, flow=30).valve_open
    assert step(c, 75, flow=30).failed
    assert not step(c, 376).valve_open
    assert step(c, 391).valve_open


def test_restart_preserves_cooldown_and_three_attempt_limit(tmp_path):
    store = StateStore(tmp_path / 'purge.json')
    c = BrunnenEntlueftung(store)
    for start in (0, 400, 800):
        step(c, start)
        assert step(c, start+15).event == 'start'
        assert step(c, start+75).failed
    restored = BrunnenEntlueftung(store)
    assert not step(restored, 1100).valve_open
    assert not step(restored, 1200).valve_open
    assert not step(restored, 1300).valve_open
    step(restored, 3700)
    assert step(restored, 3715).event == 'start'


@pytest.mark.parametrize('change', [dict(speed=40), dict(flow=20), dict(flow=None),
                                  dict(pressure=2), dict(allowed=False), dict(locked=True)])
def test_normal_operation_and_interlocks_do_not_start_purge(change):
    c = BrunnenEntlueftung()
    step(c, 0, **change)
    assert not step(c, 60, **change).valve_open
