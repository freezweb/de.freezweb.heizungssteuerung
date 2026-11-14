import math

import pytest

from heizung.lib.pool_storage import PoolStorageController


def update(controller, now=0, **changes):
    values = dict(enabled=True, mode="Auto", actual_c=34.9, target_c=35.0,
                  maximum_c=55.0, gain=15.0, manual_target_c=55.0)
    values.update(changes)
    return controller.update(now_s=now, **values)


def test_small_deficit_immediately_requests_heat_without_one_degree_wait():
    state = update(PoolStorageController())
    assert state.allowed
    assert state.storage_target_c == 36.5
    assert state.control == "pi"


def test_integral_retains_loss_compensation_at_setpoint():
    controller = PoolStorageController(filter_time_s=1)
    for now in range(0, 7201, 10):
        result = update(controller, now)
    assert result.integral_k == pytest.approx(1.5)
    for now in range(7210, 7801, 10):
        result = update(controller, now, actual_c=35.0)
    assert result.storage_target_c > 36.4
    assert result.allowed


def test_saturation_does_not_wind_up():
    controller = PoolStorageController()
    for now in range(0, 20001, 10):
        result = update(controller, now, actual_c=30)
    assert result.storage_target_c == 55
    assert result.integral_k == 0


def test_sensor_step_is_filtered_and_output_is_slew_limited():
    controller = PoolStorageController()
    initial = update(controller)
    result = update(controller, 10, actual_c=34.0)
    assert 34.0 < result.filtered_actual_c < 34.9
    assert result.storage_target_c - initial.storage_target_c <= 0.09


@pytest.mark.parametrize('actual', [None, float('nan'), float('inf'), -1, 85])
def test_invalid_measurement_blocks_without_smoothing_or_hold(actual):
    controller = PoolStorageController()
    update(controller)
    result = update(controller, 1, actual_c=actual)
    assert not result.allowed
    assert result.storage_target_c is None
    assert controller.filtered_c is None
    assert controller.integral_k == 0


@pytest.mark.parametrize('target', [35.0, 36.0, 40.0])
@pytest.mark.parametrize('excess', [3.0, 3.1])
def test_overtemperature_immediately_blocks_despite_filter_and_ramp(target, excess):
    controller = PoolStorageController()
    update(controller, actual_c=target-1, target_c=target)
    result = update(controller, 1, actual_c=target+excess, target_c=target)
    assert not result.allowed
    assert result.storage_target_c == target
    assert result.reason == 'pool_uebertemperatur'
    assert controller.integral_k == 0


@pytest.mark.parametrize('excess', [0.49, 0.5, 0.51, 1.0, 2.99])
def test_below_emergency_limit_does_not_reset_loss_compensation(excess):
    controller = PoolStorageController(filter_time_s=1)
    for now in range(0, 7201, 10):
        update(controller, now)
    learned = controller.integral_k
    result = update(controller, 7210, actual_c=35+excess)
    assert result.allowed
    assert result.reason == 'stetig_regeln'
    assert 0 < result.integral_k < learned
    assert result.filtered_actual_c is not None
    recovered = update(controller, 7220, actual_c=34.9)
    assert recovered.allowed
    assert recovered.integral_k > 0
    assert recovered.storage_target_c > 35


def test_noise_around_old_cutoff_keeps_pi_state():
    controller = PoolStorageController(filter_time_s=1)
    for now in range(0, 7201, 10):
        update(controller, now)
    for now in range(7210, 7510, 10):
        result = update(controller, now, actual_c=35.49 if now % 20 else 35.51)
        assert result.allowed
        assert result.integral_k > 1.0
        assert result.reason == 'stetig_regeln'


def test_revoked_permission_clears_integral_and_blocks():
    controller = PoolStorageController()
    for now in range(0, 1001, 10):
        update(controller, now)
    assert controller.integral_k > 0
    result = update(controller, 1001, permitted=False)
    assert not result.allowed
    assert controller.integral_k == 0


def test_manual_disabled_and_off_preserve_original_paths():
    controller = PoolStorageController()
    assert update(controller, mode='Hand', actual_c=None).storage_target_c == 55
    assert update(controller, enabled=False, actual_c=None).allowed
    assert not update(controller, mode='Aus').allowed


@pytest.mark.parametrize('now', [-1, 100000])
def test_clock_jump_or_long_gap_does_not_integrate_missing_time(now):
    controller = PoolStorageController()
    update(controller)
    result = update(controller, now)
    assert result.integral_k == 0


def test_lower_target_and_limit_take_effect_without_old_integral_or_ramp():
    controller = PoolStorageController()
    update(controller, actual_c=30)
    result = update(controller, 1, target_c=32, maximum_c=40, actual_c=31.9)
    assert result.storage_target_c == 33.5
    assert result.integral_k == 0


def test_integral_reduces_for_negative_error():
    controller = PoolStorageController(filter_time_s=1)
    for now in range(0, 7201, 10):
        update(controller, now)
    previous = controller.integral_k
    result = update(controller, 7230, actual_c=35.01)
    assert 0 <= result.integral_k < previous


def test_zero_gain_does_not_create_hidden_heat_offset():
    controller = PoolStorageController()
    for now in range(0, 10001, 10):
        result = update(controller, now, gain=0)
    assert result.storage_target_c == 35
    assert result.integral_k == 0


def test_integral_unwinds_even_when_output_is_at_lower_limit():
    controller = PoolStorageController(filter_time_s=1)
    for now in range(0, 3601, 10):
        update(controller, now)
    assert controller.integral_k > 0
    for now in range(3610, 7201, 10):
        result = update(controller, now, actual_c=35.4)
    assert result.storage_target_c == 35
    assert result.integral_k == 0


def test_synthetic_17m3_pool_compensates_steady_losses_without_large_deadband():
    # Illustrative energy balance only, not a fitted model of the live exchanger.
    controller = PoolStorageController()
    pool, storage = 34.8, 38.0
    final_hours = []
    for now in range(0, 24 * 3600, 10):
        result = update(controller, now, actual_c=pool)
        storage += (result.storage_target_c - storage) * (1 - math.exp(-10 / 300))
        transfer_kw = max(0.0, storage - pool) if result.allowed else 0.0
        pool += (transfer_kw - 2.5) * 10 / (3600 * 19.8)
        if now >= 20 * 3600:
            final_hours.append(pool)
    assert max(abs(value - 35.0) for value in final_hours) < 0.1
    assert result.integral_k > 2


@pytest.mark.parametrize('excess', [0, 3])
def test_pi_holding_request_and_cutoff_reach_existing_storage_and_routing(excess):
    from test_oelbrenner_safety import _io_map, _TestConfig
    from heizung.__main__ import _compute_auto_outputs
    from heizung.lib.failsafe import FailsafeState
    from heizung.lib.freigaben import Freigaben
    from heizung.lib.iohw import HardwareSnapshot
    from heizung.lib.regler import ReglerParameter

    controller = PoolStorageController(filter_time_s=1)
    for now in range(0, 7201, 10):
        update(controller, now)
    for now in range(7210, 7801, 10):
        control = update(controller, now, actual_c=35+excess)
    config = _TestConfig(_io_map(), {'brauchwasser': {'kessel_reserve_k': 15}})
    parameters = ReglerParameter(brauchwasser_soll_c=55, brauchwasser_hysterese_k=1)
    mqtt = type('Mqtt', (), {'demands': {}, 'pv': {}})()
    permissions = Freigaben(sources={'oelbrenner': True}, sinks={'brauchwasser': True})
    routing, storage, *_ = _compute_auto_outputs(
        config, mqtt, HardwareSnapshot(rtd={'RTD01': 40, 'RTD03': 35}),
        FailsafeState(False, (), None), permissions, parameters,
        False, False, 0, False, False, pool_storage_state=control,
    )
    assert storage.active is (excess < 3)
    assert storage.soll_c == control.storage_target_c
    if excess < 3:
        assert routing.vl_soll == pytest.approx(control.storage_target_c + 15)
    else:
        assert storage.reason == 'pool_speicher_pool_uebertemperatur'
    assert parameters.brauchwasser_soll_c == 55
