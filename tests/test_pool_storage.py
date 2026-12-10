import pytest

from heizung.lib.pool_storage import compute_pool_storage
from heizung.lib.regler import ReglerParameter
from heizung.lib.state import StateStore


def state(**kwargs):
    return compute_pool_storage(**(dict(enabled=True, mode="Auto", actual_c=33,
        target_c=35, maximum_c=55, gain=10, manual_target_c=55) | kwargs))


@pytest.mark.parametrize("actual,expected", [(28,55),(33,55),(34,45),(34.5,40),(35,35),(36,35)])
def test_relative_curve(actual, expected):
    assert state(actual_c=actual).storage_target_c == expected


def test_changed_pool_target_is_used():
    assert state(actual_c=31, target_c=32).storage_target_c == 42
    assert state(actual_c=32, target_c=32).storage_target_c == 32


@pytest.mark.parametrize("actual", [None, float("nan"), float("inf"), -1, 85])
def test_missing_or_invalid_temperature_blocks_auto(actual):
    result = state(actual_c=actual)
    assert not result.allowed
    assert result.storage_target_c is None


def test_hand_and_off_modes():
    assert state(mode="Hand", actual_c=None, manual_target_c=51).storage_target_c == 51
    assert state(mode="Hand", actual_c=None).allowed
    assert not state(mode="Aus").allowed
    assert state(enabled=False).storage_target_c == 55


@pytest.mark.parametrize("mode", ["Auto", "Frostschutz"])
def test_parameters_persist_and_reject_invalid_values(tmp_path, mode):
    store = StateStore(tmp_path / "regler.json")
    r = ReglerParameter.from_settings({}, store)
    assert r.set("pool_speicher_modus", mode)
    assert r.set("pool_speicher_max_c", 54)
    assert r.set("pool_speicher_verstaerkung", 8)
    assert not r.set("pool_speicher_modus", "invalid")
    assert not r.set("pool_speicher_max_c", "nan")
    saved = ReglerParameter.from_settings({}, StateStore(store.path))
    assert saved.pool_speicher_modus == mode
    assert saved.pool_speicher_max_c == 54
    assert saved.pool_speicher_verstaerkung == 8


def test_effective_target_reaches_brauchwasser_and_routing():
    from test_oelbrenner_safety import _io_map, _TestConfig
    from heizung.__main__ import _compute_auto_outputs
    from heizung.lib.iohw import HardwareSnapshot
    from heizung.lib.failsafe import FailsafeState
    from heizung.lib.freigaben import Freigaben

    config = _TestConfig(_io_map(), {"brauchwasser": {"kessel_reserve_k": 15}})
    regler = ReglerParameter(brauchwasser_soll_c=55, brauchwasser_hysterese_k=1)
    mqtt = type("Mqtt", (), {"demands": {}, "pv": {}})()
    freigaben = Freigaben(sources={"oelbrenner": True}, sinks={"brauchwasser": True})
    def run(control, absence=None):
        return _compute_auto_outputs(config, mqtt, HardwareSnapshot(rtd={"RTD01": 40, "RTD03": 34}),
            FailsafeState(False, (), None), freigaben, regler, False, False, 0, False, False,
            pool_storage_state=control, brauchwasser_abwesenheit_state=absence)

    routing, bw, *_ = run(state(actual_c=34))
    assert bw.soll_c == 45
    assert bw.active
    assert routing.vl_soll == 60
    assert regler.brauchwasser_soll_c == 55
    _, bw, *_ = run(state(actual_c=35))
    assert bw.soll_c == 35
    _, bw, *_ = run(state(actual_c=None))
    assert not bw.active
    _, bw, *_ = run(state(mode="Aus"))
    assert not bw.active
    from heizung.lib.brauchwasser_abwesenheit import BrauchwasserAbwesenheitState
    absence = BrauchwasserAbwesenheitState(True, "auto", False, False, True, "abwesend")
    _, bw, *_ = run(state(actual_c=34), absence)
    assert bw.active
