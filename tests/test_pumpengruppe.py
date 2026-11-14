from pathlib import Path

import pytest

from heizung.__main__ import _apply_pump_group_vl_controls
from heizung.lib.config import AppConfig, ChannelConfig, IoMap
from heizung.lib.iohw import HardwareSnapshot
from heizung.lib.keller_relais import KellerRelayConfig
from heizung.lib.mqtt_bridge import Demand, MqttBridge
from heizung.lib.pool_heating import PoolHeatingState
from heizung.lib.pumpengruppe import PumpGroupConfig, PumpGroupSnapshot, pump_group_configs_from_settings


def test_pump_group_config_ignores_disabled_groups():
    configs = pump_group_configs_from_settings(
        {
            "pumpengruppen": {
                "nebengeb": {
                    "enabled": False,
                    "host": "10.1.20.189",
                }
            }
        }
    )

    assert configs == {}


def test_pump_group_config_maps_nebengebaeude_components():
    configs = pump_group_configs_from_settings(
        {
            "pumpengruppen": {
                "nebengeb": {
                    "enabled": True,
                    "host": "10.1.20.189",
                    "unit_id": 30,
                    "pump_component": "pumpe_nebengeb",
                    "mixer_component": "sv_nebengeb_pct",
                    "vl_component": "vl_nebengeb",
                    "rl_component": "rl_nebengeb",
                }
            }
        }
    )

    assert configs["nebengeb"] == PumpGroupConfig(
        name="nebengeb",
        enabled=True,
        host="10.1.20.189",
        unit_id=30,
        pump_component="pumpe_nebengeb",
        mixer_component="sv_nebengeb_pct",
        vl_component="vl_nebengeb",
        rl_component="rl_nebengeb",
    )


def test_pump_group_snapshot_decodes_status_bits():
    snapshot = PumpGroupSnapshot(online=True, status=(1 << 2) | (1 << 3))

    assert snapshot.moving is True
    assert snapshot.pump_on is True


def test_nebengebaeude_mixer_closes_when_flow_is_too_hot():
    app_config = _pump_group_app_config()
    mqtt = _mqtt_with_nebengeb_demand(31.0)
    auto_ao = {"AO04": 100.0}

    _apply_pump_group_vl_controls(
        app_config,
        mqtt,
        HardwareSnapshot(rtd={"RTD13": 33.0}),
        {"DO18": True},
        auto_ao,
        applied_ao={},
        pump_group_snapshots={"nebengeb": PumpGroupSnapshot(online=True, position_pct=100.0)},
    )

    assert auto_ao["AO04"] == 84.0


def test_nebengebaeude_mixer_opens_when_flow_is_too_cold():
    app_config = _pump_group_app_config()
    mqtt = _mqtt_with_nebengeb_demand(35.0)
    auto_ao = {"AO04": 40.0}

    _apply_pump_group_vl_controls(
        app_config,
        mqtt,
        HardwareSnapshot(rtd={"RTD13": 33.0}),
        {"DO18": True},
        auto_ao,
        applied_ao={},
        pump_group_snapshots={"nebengeb": PumpGroupSnapshot(online=True, position_pct=40.0)},
    )

    assert auto_ao["AO04"] == 56.0


def test_nebengebaeude_mixer_holds_inside_hysteresis():
    app_config = _pump_group_app_config()
    mqtt = _mqtt_with_nebengeb_demand(31.0)
    auto_ao = {"AO04": 75.0}

    _apply_pump_group_vl_controls(
        app_config,
        mqtt,
        HardwareSnapshot(rtd={"RTD13": 31.2}),
        {"DO18": True},
        auto_ao,
        applied_ao={},
        pump_group_snapshots={"nebengeb": PumpGroupSnapshot(online=True, position_pct=75.0)},
    )

    assert auto_ao["AO04"] == 75.0


def test_nebengebaeude_mixer_does_not_open_when_pump_route_is_inactive():
    app_config = _pump_group_app_config()
    mqtt = _mqtt_with_nebengeb_demand(35.0)
    auto_ao = {"AO04": 0.0}

    _apply_pump_group_vl_controls(
        app_config,
        mqtt,
        HardwareSnapshot(rtd={"RTD13": 30.0}),
        {"DO18": False},
        auto_ao,
        applied_ao={},
        pump_group_snapshots={"nebengeb": PumpGroupSnapshot(online=True, position_pct=0.0)},
    )

    assert auto_ao["AO04"] == 0.0


def test_pool_follower_opens_mixer_towards_dynamic_flow_target():
    app_config = _pool_group_app_config()
    auto_ao = {"AO08": 40.0}

    _apply_pump_group_vl_controls(
        app_config,
        MqttBridge({}),
        HardwareSnapshot(rtd={"RTD11": 35.0}),
        {"DO19": True},
        auto_ao,
        applied_ao={"AO08": 40.0},
        pump_group_snapshots={},
        relay_next_control_ts={},
        relay_vl_samples={},
        now_ts=1000.0,
        pool_heating_state=PoolHeatingState(True, True, 35.0, 30.0, 45.0, 5.0, "heizen"),
    )

    assert auto_ao["AO08"] == 55.0


def test_pool_follower_closes_on_invalid_flow_sensor():
    app_config = _pool_group_app_config()
    auto_ao = {"AO08": 80.0}

    _apply_pump_group_vl_controls(
        app_config,
        MqttBridge({}),
        HardwareSnapshot(rtd={"RTD11": 850.0}),
        {"DO19": True},
        auto_ao,
        applied_ao={"AO08": 80.0},
        pump_group_snapshots={},
        pool_heating_state=PoolHeatingState(True, True, 35.0, 30.0, 45.0, 5.0, "heizen"),
    )

    assert auto_ao["AO08"] == 0.0


@pytest.mark.parametrize("active_group", ["fbh_eg", "hk_backup", None])
@pytest.mark.parametrize("legacy_bridge_setting", [True, False])
def test_single_keller_demand_does_not_open_other_mixer(active_group, legacy_bridge_setting):
    app_config = _keller_relay_app_config()
    # Old deployed settings must not reactivate the removed hydraulic workaround.
    app_config.settings["hydraulik"]["fbh_hk_backup_mischer_bruecke"] = legacy_bridge_setting
    mqtt = MqttBridge({})
    if active_group:
        mqtt.demands[active_group] = Demand(aktiv=True, vl_soll=35.0)
    auto_do = {"K-DO01": active_group == "fbh_eg", "K-DO03": active_group == "hk_backup"}
    auto_ao = {"K-AO02": 40.0 if active_group == "fbh_eg" else 0.0,
               "K-AO04": 40.0 if active_group == "hk_backup" else 0.0}
    relay_config = KellerRelayConfig.from_settings({"keller_relais": {"enabled": True}})

    _apply_pump_group_vl_controls(
        app_config,
        mqtt,
        HardwareSnapshot(rtd={"K-RTD01": 23.0, "K-RTD03": 23.0}),
        auto_do,
        auto_ao,
        applied_ao={},
        pump_group_snapshots={},
        keller_relay_config=relay_config,
        keller_relay_snapshot={"fbh_eg": {"position_pct": auto_ao["K-AO02"]},
                              "hk_backup": {"position_pct": auto_ao["K-AO04"]}},
        relay_next_control_ts={},
        relay_vl_samples={},
        now_ts=1000.0,
    )

    for name, pump, mixer in [("fbh_eg", "K-DO01", "K-AO02"),
                              ("hk_backup", "K-DO03", "K-AO04")]:
        assert auto_do[pump] is (active_group == name)
        if active_group == name:
            assert 40.0 < auto_ao[mixer] < 100.0
        else:
            assert auto_ao[mixer] == 0.0


def test_hk_backup_demand_keeps_hk_backup_mixer_under_own_control():
    app_config = _keller_relay_app_config()
    mqtt = MqttBridge({})
    mqtt.demands["fbh_eg"] = Demand(aktiv=True, vl_soll=35.0)
    mqtt.demands["hk_backup"] = Demand(aktiv=True, vl_soll=50.0)
    auto_do = {"K-DO01": True, "K-DO03": True}
    auto_ao = {"K-AO02": 100.0, "K-AO04": 40.0}
    relay_config = KellerRelayConfig.from_settings({"keller_relais": {"enabled": True}})

    _apply_pump_group_vl_controls(
        app_config,
        mqtt,
        HardwareSnapshot(rtd={"K-RTD01": 23.0, "K-RTD03": 45.0}),
        auto_do,
        auto_ao,
        applied_ao={},
        pump_group_snapshots={},
        keller_relay_config=relay_config,
        keller_relay_snapshot={"hk_backup": {"position_pct": 40.0, "target_pct": 40.0}},
        relay_next_control_ts={},
        relay_vl_samples={},
        now_ts=1000.0,
    )

    assert auto_do["K-DO03"] is True
    assert auto_ao["K-AO04"] != 100.0


def _pump_group_app_config() -> AppConfig:
    return AppConfig(
        root_dir=Path("."),
        config_dir=Path("config"),
        io_map=IoMap(
            revpi={},
            do={
                "DO18": ChannelConfig(
                    "DO18",
                    "do",
                    "O_4_i17",
                    "pumpe_nebengeb",
                )
            },
            di={},
            ai={},
            ao={
                "AO04": ChannelConfig(
                    "AO04",
                    "ao",
                    "OutputValue_2_i13",
                    "sv_nebengeb_pct",
                )
            },
            rtd={
                "RTD13": ChannelConfig(
                    "RTD13",
                    "rtd",
                    "RTDValue_1_i09",
                    "vl_nebengeb",
                )
            },
        ),
        settings={
            "pumpengruppen": {
                "nebengeb": {
                    "enabled": True,
                    "host": "10.1.20.189",
                    "pump_component": "pumpe_nebengeb",
                    "mixer_component": "sv_nebengeb_pct",
                    "vl_component": "vl_nebengeb",
                    "rl_component": "rl_nebengeb",
                }
            },
            "mischer": {
                "nebengeb": {
                    "hysterese_k": 0.3,
                    "kp_pct_pro_k": 8.0,
                    "max_step_pct": 20.0,
                }
            },
        },
        mqtt={},
        modbus_map={},
    )


def _pool_group_app_config() -> AppConfig:
    return AppConfig(
        root_dir=Path("."),
        config_dir=Path("config"),
        io_map=IoMap(
            revpi={},
            do={"DO19": ChannelConfig("DO19", "do", "O_5_i17", "pumpe_pool")},
            di={},
            ai={},
            ao={"AO08": ChannelConfig("AO08", "ao", "OutputValue_2", "sv_pool_pct")},
            rtd={"RTD11": ChannelConfig("RTD11", "rtd", "RTDValue_1_i08", "pool_wt_vl")},
        ),
        settings={
            "mischer": {
                "pool": {
                    "hysterese_k": 0.4,
                    "kp_pct_pro_k": 8.0,
                    "max_step_pct": 15.0,
                    "control_interval_s": 15.0,
                }
            }
        },
        mqtt={},
        modbus_map={},
    )


def _keller_relay_app_config() -> AppConfig:
    return AppConfig(
        root_dir=Path("."),
        config_dir=Path("config"),
        io_map=IoMap(
            revpi={},
            do={
                "K-DO01": ChannelConfig("K-DO01", "do", "R1", "pumpe_fbh_eg"),
                "K-DO03": ChannelConfig("K-DO03", "do", "R4", "pumpe_hk_backup"),
            },
            di={},
            ai={},
            ao={
                "K-AO02": ChannelConfig("K-AO02", "ao", "R2/R3", "mischer_fbh_eg_pct"),
                "K-AO04": ChannelConfig("K-AO04", "ao", "R5/R6", "mischer_hk_backup_pct"),
            },
            rtd={
                "K-RTD01": ChannelConfig("K-RTD01", "rtd", "RTD2.1", "hk_backup_vl"),
                "K-RTD03": ChannelConfig("K-RTD03", "rtd", "RTD3.1", "fbh_eg_vl"),
            },
        ),
        settings={
            "hydraulik": {"fbh_hk_backup_mischer_bruecke": True},
            "mischer": {
                "fbh_eg": {
                    "hysterese_k": 0.3,
                    "kp_pct_pro_k": 8.0,
                    "max_step_pct": 8.0,
                },
                "hk_backup": {
                    "hysterese_k": 0.3,
                    "kp_pct_pro_k": 8.0,
                    "max_step_pct": 8.0,
                },
            },
        },
        mqtt={},
        modbus_map={},
    )


def _mqtt_with_nebengeb_demand(vl_soll: float) -> MqttBridge:
    mqtt = MqttBridge({})
    mqtt.demands["nebengeb"] = Demand(aktiv=True, vl_soll=vl_soll)
    return mqtt
