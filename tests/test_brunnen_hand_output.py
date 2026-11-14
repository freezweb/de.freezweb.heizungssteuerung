from pathlib import Path

from heizung.__main__ import _effective_brunnen_state, _write_outputs
from heizung.lib.brunnen import BrunnenPressureState
from heizung.lib.config import AppConfig, ChannelConfig, IoMap
from heizung.lib.hand_auto import HandAutoManager
from heizung.lib.iohw import HardwareSnapshot, SimulatedIO
from heizung.lib.state import StateStore


def _config() -> AppConfig:
    io_map = IoMap(
        revpi={},
        do={
            "K-DO04": ChannelConfig(
                "K-DO04",
                "do",
                "Output_0",
                "brunnen_pumpe_freigabe",
            )
        },
        di={},
        ai={},
        ao={
            "K-AO01": ChannelConfig(
                "K-AO01",
                "ao",
                "OutputValue_465_1",
                "brunnen_fu_soll",
                bereich=(0.0, 100.0),
                einheit="%",
            )
        },
    )
    return AppConfig(
        root_dir=Path("."),
        config_dir=Path("config"),
        io_map=io_map,
        settings={},
        mqtt={},
        modbus_map={},
    )


async def test_brunnen_fu_hand_zero_forces_run_enable_off(tmp_path: Path):
    app_config = _config()
    io = SimulatedIO(app_config.io_map)
    hand_auto = HandAutoManager(app_config.io_map, StateStore(tmp_path / "hand.json"))
    hand_auto.set_hand("K-AO01", 0.0, now_ts=100.0)

    written_do, written_ao = await _write_outputs(
        app_config,
        app_config.io_map,
        io,
        hand_auto,
        auto_do={"K-DO04": True},
        auto_ao={"K-AO01": 100.0},
        snapshot=HardwareSnapshot(),
        now_ts=101.0,
    )

    assert written_do["K-DO04"] is False
    assert written_ao["K-AO01"] == 0.0


async def test_brunnen_run_enable_hand_off_forces_fu_zero(tmp_path: Path):
    app_config = _config()
    io = SimulatedIO(app_config.io_map)
    hand_auto = HandAutoManager(app_config.io_map, StateStore(tmp_path / "hand.json"))
    hand_auto.set_hand("K-DO04", False, now_ts=100.0)

    written_do, written_ao = await _write_outputs(
        app_config,
        app_config.io_map,
        io,
        hand_auto,
        auto_do={"K-DO04": True},
        auto_ao={"K-AO01": 100.0},
        snapshot=HardwareSnapshot(),
        now_ts=101.0,
    )

    assert written_do["K-DO04"] is False
    assert written_ao["K-AO01"] == 0.0


def test_brunnen_effective_state_clears_stale_hand_reason_in_auto(tmp_path: Path):
    app_config = _config()
    hand_auto = HandAutoManager(app_config.io_map, StateStore(tmp_path / "hand.json"))
    stale_state = BrunnenPressureState(
        active=True,
        pressure_bar=3.2,
        speed_pct=35.0,
        min_bar=2.2,
        max_bar=4.2,
        setpoint_bar=3.2,
        reason="hand_override",
    )

    state = _effective_brunnen_state(app_config, hand_auto, stale_state, True, 35.0)

    assert state.reason == "regelt"


def test_brunnen_effective_state_keeps_real_hand_reason(tmp_path: Path):
    app_config = _config()
    hand_auto = HandAutoManager(app_config.io_map, StateStore(tmp_path / "hand.json"))
    hand_auto.set_hand("K-AO01", 35.0, now_ts=100.0)
    auto_state = BrunnenPressureState(
        active=True,
        pressure_bar=3.2,
        speed_pct=35.0,
        min_bar=2.2,
        max_bar=4.2,
        setpoint_bar=3.2,
        reason="regelt",
    )

    state = _effective_brunnen_state(app_config, hand_auto, auto_state, True, 35.0)

    assert state.reason == "hand_override"
