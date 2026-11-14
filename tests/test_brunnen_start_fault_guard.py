from heizung.__main__ import _apply_brunnen_runtime_fault_guard
from heizung.lib.brunnen import BrunnenPressureState
from heizung.lib.config import AppConfig, ChannelConfig, IoMap
from heizung.lib.regler import ReglerParameter


def _config():
    return AppConfig(
        root_dir=None,
        config_dir=None,
        io_map=IoMap(
            revpi={},
            do={"DO04": ChannelConfig("DO04", "do", "DIO", "brunnen_pumpe_freigabe")},
            di={},
            ai={},
            ao={"AO01": ChannelConfig("AO01", "ao", "AIO", "brunnen_fu_soll")},
            rtd={},
        ),
        settings={
            "brunnen": {
                "min_druck_bar": 2.2,
                "flow_min_l_min": 0.2,
                "low_pressure_no_flow_retry_interval_s": 300,
            }
        },
        mqtt={},
        modbus_map={},
    )


def _state(reason, *, active=True, pressure=0.0, flow=0.0, speed=100.0):
    return BrunnenPressureState(
        active=active,
        pressure_bar=pressure,
        speed_pct=speed,
        min_bar=2.2,
        max_bar=4.2,
        setpoint_bar=3.2,
        reason=reason,
        flow_l_min=flow,
        no_flow_s=121.0,
        flow_shutdown_remaining_s=0.0,
    )


def test_low_pressure_no_flow_enters_alarm_on_ramp_down_without_forcing_ramp_to_zero():
    config = _config()
    regler = ReglerParameter.from_settings(config.settings)
    auto_do = {"DO04": True}
    auto_ao = {"AO01": 75.0}

    state, lockout_until, active, retrying, retries, event = _apply_brunnen_runtime_fault_guard(
        config,
        regler,
        None,
        auto_do,
        auto_ao,
        _state("kein_druck_kein_durchfluss_stop_rampe_runter", speed=75.0),
        None,
        False,
        False,
        0,
        1000.0,
    )

    assert state.active is True
    assert lockout_until is None
    assert active is True
    assert retrying is False
    assert retries == 0
    assert event["type"] == "fault"
    assert "Wassersaeule abgebrochen" in event["message"]
    assert auto_do["DO04"] is True
    assert auto_ao["AO01"] == 75.0


def test_low_pressure_no_flow_locks_outputs_after_stop_and_retries_later():
    config = _config()
    regler = ReglerParameter.from_settings(config.settings)
    auto_do = {"DO04": True}
    auto_ao = {"AO01": 0.0}

    stopped, lockout_until, active, retrying, retries, event = _apply_brunnen_runtime_fault_guard(
        config,
        regler,
        None,
        auto_do,
        auto_ao,
        _state("kein_druck_kein_durchfluss_stop", active=False, speed=0.0),
        None,
        True,
        False,
        0,
        1000.0,
    )

    assert stopped.active is False
    assert lockout_until == 1300.0
    assert active is True
    assert retrying is False
    assert event is None
    assert auto_do["DO04"] is False
    assert auto_ao["AO01"] == 0.0

    locked, lockout_until, active, retrying, retries, event = _apply_brunnen_runtime_fault_guard(
        config,
        regler,
        None,
        {"DO04": True},
        {"AO01": 100.0},
        _state("minderdruck_start", speed=35.0),
        lockout_until,
        active,
        retrying,
        retries,
        1100.0,
    )

    assert locked.reason == "kein_druck_kein_durchfluss_sperre"
    assert locked.active is False
    assert locked.speed_pct == 0.0
    assert event is None

    retry_state, lockout_until, active, retrying, retries, event = _apply_brunnen_runtime_fault_guard(
        config,
        regler,
        None,
        {"DO04": True},
        {"AO01": 35.0},
        _state("minderdruck_start", speed=35.0),
        lockout_until,
        active,
        retrying,
        retries,
        1301.0,
    )

    assert retry_state.reason == "minderdruck_start"
    assert lockout_until is None
    assert active is True
    assert retrying is True
    assert retries == 1
    assert event["type"] == "retry"
    assert "abgebrochener Wassersaeule" in event["message"]


def test_low_pressure_no_flow_clears_when_pressure_recovers():
    config = _config()
    regler = ReglerParameter.from_settings(config.settings)

    state, lockout_until, active, retrying, retries, event = _apply_brunnen_runtime_fault_guard(
        config,
        regler,
        None,
        {"DO04": True},
        {"AO01": 45.0},
        _state("regelt", pressure=2.4, flow=0.0, speed=45.0),
        None,
        True,
        True,
        2,
        2000.0,
    )

    assert state.reason == "regelt"
    assert lockout_until is None
    assert active is False
    assert retrying is False
    assert retries == 2
    assert event["type"] == "ok"


def test_fault_stop_stays_latched_below_arming_speed_and_reaches_lockout():
    config = _config()
    regler = ReglerParameter.from_settings(config.settings)
    speed = 79.0
    fault = True
    lockout = None
    for t in range(1000, 1200):
        outputs, analog = {"DO04": True}, {"AO01": 100.0}
        state, lockout, fault, retry, count, event = _apply_brunnen_runtime_fault_guard(
            config, regler, None, outputs, analog,
            _state("regelt", speed=100, pressure=0.9, flow=0.5),
            lockout, fault, False, 0, float(t), previous_speed_pct=speed, cycle_s=1.0)
        assert state.speed_pct <= speed
        assert analog["AO01"] == state.speed_pct
        speed = state.speed_pct
        if lockout is not None:
            break
    assert lockout is not None
    assert speed == 0
    assert outputs["DO04"] is False
    assert fault
