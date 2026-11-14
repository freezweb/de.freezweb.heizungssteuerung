import pytest

from heizung.lib.pool_storage import PoolStorageController
from heizung.lib.state import StateStore


def args(**changes):
    values = dict(enabled=True, mode='Auto', actual_c=36, target_c=36.5,
                  maximum_c=60, gain=15, manual_target_c=60)
    values.update(changes)
    return values


def learned():
    control = PoolStorageController()
    control.update(now_s=0, **args())
    control.integral_k = 14
    control.last_target_c = 58
    return control


def test_raise_maximum_keeps_integral_filter_and_ramp():
    control = learned()
    state = control.update(now_s=1, **args(maximum_c=65))
    assert state.integral_k == pytest.approx(14.001, abs=.001)
    assert state.filtered_actual_c == 36
    assert 58 <= state.storage_target_c <= 58.01


def test_raise_maximum_at_saturation_resumes_integration_without_output_drop():
    control = learned()
    control.integral_k = 16
    control.last_target_c = 60
    state = control.update(now_s=30, **args(maximum_c=65))
    assert state.integral_k > 16
    assert state.storage_target_c >= 60


def test_lower_maximum_takes_effect_immediately_without_zeroing_integral():
    control = learned()
    state = control.update(now_s=1, **args(maximum_c=45))
    assert state.integral_k == 8.5
    assert state.storage_target_c == 45


def test_lower_maximum_above_demand_preserves_integral():
    control = learned()
    state = control.update(now_s=1, **args(maximum_c=59))
    assert state.integral_k >= 14
    assert state.storage_target_c >= 58


def test_repeated_limit_edits_do_not_add_integral_or_skip_output_ramp():
    control = learned()
    for maximum in [65, 60, 70, 59] * 20:
        state = control.update(now_s=0, **args(maximum_c=maximum))
        assert state.integral_k == 14
        assert state.storage_target_c == 58


@pytest.mark.parametrize('changes', [dict(gain=12), dict(target_c=36.4)])
def test_other_parameter_changes_retain_previous_reset_policy(changes):
    control = learned()
    state = control.update(now_s=1, **args(maximum_c=65, **changes))
    assert state.integral_k == 0


@pytest.mark.parametrize('changes', [dict(actual_c=39.5), dict(actual_c=None),
                                    dict(permitted=False), dict(mode='Aus')])
def test_ceiling_edit_never_overrides_safety_or_mode(changes):
    control = learned()
    state = control.update(now_s=1, **args(maximum_c=65, **changes))
    assert not state.allowed
    assert control.integral_k == 0


@pytest.mark.parametrize('now', [-1, 301])
def test_limit_edit_does_not_hide_clock_gap(now):
    control = learned()
    state = control.update(now_s=now, **args(maximum_c=65))
    assert state.integral_k == 0


@pytest.mark.parametrize('maximum,expected_i,expected_output', [(65, 14, 58), (45, 8.5, 45)])
def test_restart_accepts_limit_only_difference_and_clamps(tmp_path, maximum, expected_i, expected_output):
    store = StateStore(tmp_path / 'state.json')
    store.save(dict(version=1, saved_at=1000, parameters=[36.5, 60, 15],
                    actual_c=36, integral_k=14, storage_target_c=58))
    control = PoolStorageController(state_store=store, wall_clock=lambda: 1010)
    state = control.update(now_s=1234, **args(maximum_c=maximum))
    assert state.integral_k == expected_i
    assert state.storage_target_c == expected_output
    assert store.load()['parameters'] == [36.5, maximum, 15]


def test_limit_change_checkpoint_is_written_immediately(tmp_path):
    store = StateStore(tmp_path / 'state.json')
    control = learned()
    control.state_store = store
    control.wall_clock = lambda: 1010
    control._last_save = 1009
    control.update(now_s=1, **args(maximum_c=65))
    assert store.load()['parameters'] == [36.5, 65, 15]
    assert store.load()['integral_k'] >= 14


@pytest.mark.parametrize('change', [dict(parameters=[36.5, 60, 12]),
                                   dict(parameters=[36.5, 80, 15]),
                                   dict(parameters=[36.5, 60]),
                                   dict(integral_k=24), dict(storage_target_c=61),
                                   dict(saved_at=-900), dict(actual_c=34)])
def test_changed_ceiling_does_not_legitimize_bad_checkpoint(tmp_path, change):
    store = StateStore(tmp_path / 'state.json')
    data = dict(version=1, saved_at=1000, parameters=[36.5, 60, 15],
                actual_c=36, integral_k=14, storage_target_c=58)
    data.update(change)
    store.save(data)
    control = PoolStorageController(state_store=store, wall_clock=lambda: 1010)
    state = control.update(now_s=1234, **args(maximum_c=65))
    assert state.integral_k == 0
