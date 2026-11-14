import pytest

from heizung.lib.pool_storage import PoolStorageController
from heizung.lib.state import StateStore


def settings(**changes):
    values = dict(enabled=True, mode="Auto", actual_c=36.0, target_c=36.0,
                  maximum_c=60.0, gain=15.0, manual_target_c=60.0)
    values.update(changes)
    return values


def checkpoint(**changes):
    data = dict(version=1, saved_at=1000.0, parameters=[36.0, 60.0, 15.0],
                actual_c=36.0, integral_k=21.8, storage_target_c=57.8)
    data.update(changes)
    return data


def controller(tmp_path, data=None, now=1010.0):
    store = StateStore(tmp_path / "pool.json")
    store.save(checkpoint() if data is None else data)
    return PoolStorageController(state_store=store, wall_clock=lambda: now), store


def test_short_restart_restores_integral_without_integrating_downtime(tmp_path):
    control, store = controller(tmp_path)
    state = control.update(now_s=90000, **settings())
    assert state.integral_k == 21.8
    assert state.storage_target_c == 57.8
    assert store.load()["saved_at"] == 1010.0


@pytest.mark.parametrize("data", [
    checkpoint(saved_at=-900), checkpoint(saved_at=1020),
    checkpoint(integral_k=float("nan")), checkpoint(integral_k=25),
    checkpoint(storage_target_c=71), checkpoint(parameters=[37, 60, 15]),
    checkpoint(actual_c=34), {"version": 1},
])
def test_invalid_checkpoint_cannot_create_heat_demand(tmp_path, data):
    control, _ = controller(tmp_path, data)
    state = control.update(now_s=20, **settings())
    assert state.integral_k == 0
    assert state.storage_target_c == 36


def test_startup_missing_input_waits_without_bypassing_validity(tmp_path):
    control, _ = controller(tmp_path)
    assert not control.update(now_s=20, **settings(actual_c=None)).allowed
    assert not control.update(now_s=30, permitted=False, **settings()).allowed
    assert control.update(now_s=40, **settings()).storage_target_c == 57.8


@pytest.mark.parametrize("changes", [dict(actual_c=39), dict(mode="Aus"), dict(mode="Hand")])
def test_overtemperature_or_mode_change_discards_pending_state(tmp_path, changes):
    control, store = controller(tmp_path)
    control.update(now_s=20, **settings(**changes))
    assert store.load() == {}
    assert control.update(now_s=30, **settings()).integral_k == 0


@pytest.mark.parametrize("changes", [dict(actual_c=None), dict(permitted=False)])
def test_running_sensor_or_permission_loss_clears_checkpoint(tmp_path, changes):
    control, store = controller(tmp_path)
    control.update(now_s=20, **settings())
    control.update(now_s=30, **settings(**changes))
    assert store.load() == {}
    assert control.update(now_s=40, **settings()).integral_k == 0


def test_changed_parameters_do_not_reuse_integral(tmp_path):
    control, store = controller(tmp_path)
    control.update(now_s=20, **settings())
    state = control.update(now_s=30, **settings(gain=12))
    assert state.integral_k == 0
    assert store.load() == {}


def test_save_is_periodic_and_reloads_with_real_json(tmp_path):
    now = [1010.0]
    control, store = controller(tmp_path)
    control.wall_clock = lambda: now[0]
    control.update(now_s=20, **settings())
    now[0] = 1020
    control.update(now_s=30, **settings())
    assert store.load()["saved_at"] == 1010
    now[0] = 1040
    control.update(now_s=50, **settings())
    assert store.load()["saved_at"] == 1040
    restarted = PoolStorageController(state_store=store, wall_clock=lambda: 1045)
    assert restarted.update(now_s=100000, **settings()).storage_target_c == 57.8
