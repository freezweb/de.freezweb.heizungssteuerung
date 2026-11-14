import pytest

from heizung.__main__ import (
    _brunnen_output_ids,
    _compute_auto_outputs,
    _compute_oelbrenner_brauchwasser_heat,
    _compute_oelbrenner_common_heat,
    _write_outputs,
)
from heizung.lib.brauchwasser import BrauchwasserState
from heizung.lib.brauchwasser_abwesenheit import BrauchwasserAbwesenheitState
from heizung.lib.config import ChannelConfig, IoMap
from heizung.lib.failsafe import FailsafeState
from heizung.lib.freigaben import Freigaben
from heizung.lib.hand_auto import HandAutoManager
from heizung.lib.iohw import HardwareSnapshot, SimulatedIO
from heizung.lib.mqtt_bridge import Demand
from heizung.lib.regler import ReglerParameter
from heizung.lib.routing import RoutingState
from heizung.lib.state import StateStore


def _io_map() -> IoMap:
    return IoMap(
        revpi={},
        do={
            "DO01": ChannelConfig("DO01", "do", "O_1", "brenner"),
            "DO02": ChannelConfig("DO02", "do", "O_2", "pumpe_bw_lade"),
            "DO03": ChannelConfig("DO03", "do", "O_3", "wp1_freigabe"),
            "DO04": ChannelConfig("DO04", "do", "O_4", "wp2_freigabe"),
            "DO05": ChannelConfig("DO05", "do", "O_5", "bwwp_freigabe"),
            "DO18": ChannelConfig("DO18", "do", "O_4_i17", "pumpe_nebengeb"),
            "DO19": ChannelConfig("DO19", "do", "O_5_i17", "pumpe_pool"),
            "DO23": ChannelConfig("DO23", "do", "O_9_i17", "pumpe_wp1"),
            "K-DO01": ChannelConfig("K-DO01", "do", "O_1", "pumpe_fbh_eg"),
            "K-DO02": ChannelConfig("K-DO02", "do", "O_2", "pumpe_klima_og"),
            "K-DO03": ChannelConfig("K-DO03", "do", "O_3", "pumpe_hk_backup"),
            "K-DO04": ChannelConfig("K-DO04", "do", "O_4", "brunnen_pumpe_freigabe"),
            "DO06": ChannelConfig("DO06", "do", "O_6", "brunnen_mv"),
        },
        di={
            "DI12": ChannelConfig(
                "DI12",
                "di",
                "I_12",
                "oelbrenner_wasserdruck_stoerung",
                polaritaet="NC_SAFE_HIGH",
            ),
            "DI14": ChannelConfig("DI14", "di", "I_14", "brenner_stoerung"),
            "DI15": ChannelConfig(
                "DI15",
                "di",
                "I_1_i17",
                "oelbrenner_stb_stoerung",
                polaritaet="NC_SAFE_HIGH",
            ),
        },
        ai={},
        ao={
            "AO01": ChannelConfig("AO01", "ao", "AO_1", "wp1_vl_soll"),
            "AO02": ChannelConfig("AO02", "ao", "AO_2", "wp2_vl_soll"),
            "AO03": ChannelConfig("AO03", "ao", "AO_3", "bwwp_vl_soll"),
            "K-AO01": ChannelConfig("K-AO01", "ao", "AO_1", "brunnen_fu_soll"),
            "K-AO03": ChannelConfig("K-AO03", "ao", "AO_3", "mischer_klima_og_pct"),
        },
        rtd={
            "RTD01": ChannelConfig("RTD01", "rtd", "RTD_1", "vl_sammel"),
            "RTD03": ChannelConfig("RTD03", "rtd", "RTD_3", "bw_oben"),
            "K-RTD03": ChannelConfig("K-RTD03", "rtd", "RTD_3", "klima_og_vl"),
        },
    )


class _TestConfig:
    def __init__(self, io_map: IoMap, settings: dict) -> None:
        self.io_map = io_map
        self.settings = settings

    def setting(self, path: str, default=None):
        node = self.settings
        for part in path.split("."):
            if not isinstance(node, dict) or part not in node:
                return default
            node = node[part]
        return node


@pytest.mark.asyncio
@pytest.mark.parametrize(
    ("di", "expected"),
    [
        ({"DI12": True, "DI14": False, "DI15": True}, True),
        ({"DI12": False, "DI14": False, "DI15": True}, False),
        ({"DI12": True, "DI14": False, "DI15": False}, False),
        ({"DI12": True, "DI14": True, "DI15": True}, True),
    ],
)
async def test_oelbrenner_safety_chain_hard_locks_burner_output(tmp_path, di, expected):
    io_map = _io_map()
    io = SimulatedIO(io_map)
    hand = HandAutoManager(io_map, StateStore(tmp_path / "hand.json"), default_timeout_min=None)
    hand.set_hand("DO01", True, now_ts=100.0)

    applied_do, _applied_ao = await _write_outputs(
        app_config=type("Config", (), {"io_map": io_map})(),
        local_io_map=io_map,
        io_backend=io,
        hand_auto=hand,
        auto_do={"DO01": True},
        auto_ao={},
        snapshot=HardwareSnapshot(di=di),
        now_ts=101.0,
    )

    assert applied_do["DO01"] is expected
    assert io.do_values["DO01"] is expected


@pytest.mark.asyncio
async def test_burner_fault_keeps_burner_demand_for_physical_reset(tmp_path):
    io_map = _io_map()
    io = SimulatedIO(io_map)
    hand = HandAutoManager(io_map, StateStore(tmp_path / "hand.json"), default_timeout_min=None)

    applied_do, _applied_ao = await _write_outputs(
        app_config=type("Config", (), {"io_map": io_map})(),
        local_io_map=io_map,
        io_backend=io,
        hand_auto=hand,
        auto_do={"DO01": True},
        auto_ao={},
        snapshot=HardwareSnapshot(di={"DI12": True, "DI14": True, "DI15": True}),
        now_ts=101.0,
    )

    assert applied_do["DO01"] is True
    assert io.do_values["DO01"] is True


@pytest.mark.asyncio
@pytest.mark.parametrize("hand_value", [None, False, True])
async def test_water_shortage_blocks_only_automatic_heating_pumps(tmp_path, hand_value):
    io_map = _io_map()
    io = SimulatedIO(io_map)
    hand = HandAutoManager(io_map, StateStore(tmp_path / "hand.json"), default_timeout_min=None)
    pump_ids = ("DO02", "DO18", "DO19", "DO23", "K-DO01", "K-DO02", "K-DO03")
    if hand_value is not None:
        for channel_id in pump_ids:
            hand.set_hand(channel_id, hand_value, now_ts=100.0)

    applied_do, _applied_ao = await _write_outputs(
        app_config=type("Config", (), {"io_map": io_map})(),
        local_io_map=io_map,
        io_backend=io,
        hand_auto=hand,
        auto_do={**{channel_id: True for channel_id in pump_ids}, "K-DO04": True},
        auto_ao={},
        snapshot=HardwareSnapshot(di={"DI12": False, "DI14": False, "DI15": True}),
        now_ts=101.0,
    )

    for channel_id in pump_ids:
        assert applied_do[channel_id] is (hand_value is True)
        assert io.do_values[channel_id] is (hand_value is True)
        assert hand.apply(io_map.do[channel_id], False, 102.0)[1] is (hand_value is not None)

    assert applied_do["K-DO04"] is True


@pytest.mark.asyncio
async def test_return_from_hand_to_auto_respects_pressure_fault(tmp_path):
    io_map = _io_map()
    hand = HandAutoManager(io_map, StateStore(tmp_path / "hand.json"), default_timeout_min=None)
    hand.set_hand("DO02", True, now_ts=100.0)
    io = SimulatedIO(io_map)
    config = _TestConfig(io_map, {})
    kwargs = dict(app_config=config, local_io_map=io_map, io_backend=io,
                  hand_auto=hand, auto_do={"DO02": True}, auto_ao={},
                  snapshot=HardwareSnapshot(di={"DI12": False}), now_ts=101.0)
    applied, _ = await _write_outputs(**kwargs)
    assert applied["DO02"] is True
    hand.set_auto("DO02")
    applied, _ = await _write_outputs(**kwargs)
    assert applied["DO02"] is False


@pytest.mark.asyncio
async def test_sunex_circulation_returns_to_auto_on_with_pressure_ok(tmp_path):
    io_map=_io_map()
    hand=HandAutoManager(io_map,StateStore(tmp_path/'hand.json'))
    hand.set_hand('DO23',True,100)
    hand.set_auto('DO23')
    applied,_=await _write_outputs(_TestConfig(io_map,{}),io_map,SimulatedIO(io_map),
        hand,{'DO23':True},{},HardwareSnapshot(di={'DI12':True}),101)
    assert applied['DO23'] is True
    assert not hand.snapshot().get('DO23',{}).get('hand',False)


@pytest.mark.asyncio
async def test_decentral_heating_pump_pressure_lock_reaches_command(tmp_path):
    from heizung.__main__ import _write_pump_groups

    io_map = _io_map()
    io_map.do["PG01"] = ChannelConfig("PG01", "do", "PG01", "pumpe_wp1")
    config = _TestConfig(io_map, {"pumpengruppen": {"wp1": {
        "enabled": True, "host": "example.invalid", "pump_component": "pumpe_wp1",
    }}})
    assert "PG01" in _brunnen_output_ids(config)
    hand = HandAutoManager(io_map, StateStore(tmp_path / "hand.json"), default_timeout_min=None)
    applied, ao = await _write_outputs(
        config, io_map, SimulatedIO(io_map), hand, {"PG01": True}, {},
        HardwareSnapshot(di={"DI12": False}), 101.0,
        only_channel_ids=_brunnen_output_ids(config),
        disabled_physical_output_components={"pumpe_wp1"},
    )

    class Client:
        async def write_command(self, *, pump_on, target_pct):
            self.pump_on = pump_on

    client = Client()
    await _write_pump_groups(config, {"wp1": client}, applied, ao)
    assert client.pump_on is False


def test_fast_output_set_includes_burner_for_safety_checks():
    io_map = _io_map()
    app_config = type("Config", (), {"io_map": io_map})()

    assert "DO01" in _brunnen_output_ids(app_config)
    for channel_id in ("DO02", "DO18", "DO19", "K-DO01", "K-DO02", "K-DO03"):
        assert channel_id in _brunnen_output_ids(app_config)


def test_oelbrenner_common_heat_stops_when_flow_temperature_is_satisfied():
    io_map = _io_map()
    app_config = type("Config", (), {"io_map": io_map, "setting": lambda _self, _path, default=None: default})()
    routing = RoutingState(
        common_active=True,
        active_demands=("klima_og",),
        common_demands=("klima_og",),
        source_count=0,
        active_sources=("oelbrenner",),
        vl_soll=23.0,
        pool_active=False,
        bwwp_active=False,
        failsafe_active=False,
    )
    snapshot = HardwareSnapshot(rtd={"RTD01": 26.5})

    assert _compute_oelbrenner_common_heat(app_config, snapshot, routing, True, True) is False


def test_oelbrenner_common_heat_uses_hysteresis_for_on_off_control():
    io_map = _io_map()
    app_config = type("Config", (), {"io_map": io_map, "setting": lambda _self, _path, default=None: default})()
    routing = RoutingState(
        common_active=True,
        active_demands=("fbh_eg",),
        common_demands=("fbh_eg",),
        source_count=0,
        active_sources=("oelbrenner",),
        vl_soll=40.0,
        pool_active=False,
        bwwp_active=False,
        failsafe_active=False,
    )

    assert _compute_oelbrenner_common_heat(app_config, HardwareSnapshot(rtd={"RTD01": 34.8}), routing, True, False) is True
    assert _compute_oelbrenner_common_heat(app_config, HardwareSnapshot(rtd={"RTD01": 39.5}), routing, True, True) is True
    assert _compute_oelbrenner_common_heat(app_config, HardwareSnapshot(rtd={"RTD01": 39.5}), routing, True, False) is False


def test_oelbrenner_brauchwasser_heat_uses_separate_kessel_hysteresis():
    app_config = _TestConfig(
        _io_map(),
        {"regelung": {"oelbrenner_brauchwasser_hysterese_k": 5.0}},
    )
    brauchwasser = BrauchwasserState(
        enabled=True,
        active=True,
        temp_oben_c=31.0,
        temp_unten_c=None,
        soll_c=35.0,
        hysterese_k=1.0,
        kessel_reserve_k=15.0,
        einschalt_c=34.0,
        reason="hysterese_halten",
        quelle="gesamtwaermekreis",
    )

    assert _compute_oelbrenner_brauchwasser_heat(
        app_config, HardwareSnapshot(rtd={"RTD01": 50.0}), brauchwasser, True
    ) is False
    assert _compute_oelbrenner_brauchwasser_heat(
        app_config, HardwareSnapshot(rtd={"RTD01": 49.9}), brauchwasser, False
    ) is False
    assert _compute_oelbrenner_brauchwasser_heat(
        app_config, HardwareSnapshot(rtd={"RTD01": 47.0}), brauchwasser, True
    ) is True
    assert _compute_oelbrenner_brauchwasser_heat(
        app_config, HardwareSnapshot(rtd={"RTD01": 45.0}), brauchwasser, False
    ) is True


def test_klima_og_cooling_takes_sink_out_of_heating_and_opens_well_loop():
    io_map = _io_map()
    app_config = _TestConfig(
        io_map,
        {
            "hydraulik": {"common_heat_demands": ["klima_og"]},
            "regelung": {"mischer_reserve_k": 5, "oelbrenner_unterstuetzung": True},
            "klima_og": {
                "kuehlung_enabled": True,
                "kuehlung_max_vl_soll_c": 25,
                "kuehlung_hysterese_k": 1,
            },
            "brunnen": {"fu_start_pct": 22},
        },
    )
    mqtt = type("Mqtt", (), {"demands": {"klima_og": Demand(True, 18.0)}})()
    freigaben = Freigaben(
        sources={"oelbrenner": True, "wp1": False, "wp2": False, "bwwp": False},
        sinks={"brauchwasser": False, "fbh_eg": False, "klima_og": True, "nebengeb": False, "hk_backup": False, "pool": False},
    )

    routing_state, _bw, _brunnen, auto_do, auto_ao, oelbrenner_common_active, cooling_active = _compute_auto_outputs(
        app_config,
        mqtt,
        HardwareSnapshot(rtd={"K-RTD03": 26.0, "RTD01": 20.0}),
        FailsafeState(False, (), None),
        freigaben,
        ReglerParameter.from_settings(app_config.settings),
        False,
        False,
        0.0,
        False,
        False,
    )

    assert cooling_active is True
    assert oelbrenner_common_active is False
    assert routing_state.common_demands == ()
    assert auto_do["DO01"] is False
    assert auto_do["DO06"] is True
    assert auto_do["K-DO02"] is True
    assert auto_do["K-DO04"] is True
    assert auto_ao["K-AO03"] == 0.0
    assert auto_ao["K-AO01"] == 22.0


def test_klima_og_cooling_is_disabled_by_default():
    io_map = _io_map()
    app_config = _TestConfig(
        io_map,
        {
            "hydraulik": {"common_heat_demands": ["klima_og"]},
            "regelung": {"mischer_reserve_k": 5, "oelbrenner_unterstuetzung": True},
        },
    )
    mqtt = type("Mqtt", (), {"demands": {"klima_og": Demand(True, 18.0)}})()
    freigaben = Freigaben(
        sources={"oelbrenner": True, "wp1": False, "wp2": False, "bwwp": False},
        sinks={"brauchwasser": False, "fbh_eg": False, "klima_og": True, "nebengeb": False, "hk_backup": False, "pool": False},
    )

    _routing_state, _bw, _brunnen, auto_do, _auto_ao, _burner, cooling_active = _compute_auto_outputs(
        app_config,
        mqtt,
        HardwareSnapshot(rtd={"K-RTD03": 26.0, "RTD01": 20.0}),
        FailsafeState(False, (), None),
        freigaben,
        ReglerParameter.from_settings(app_config.settings),
        False,
        False,
        0.0,
        False,
        False,
    )

    assert cooling_active is False
    assert auto_do["DO06"] is False


def test_brauchwasser_uses_own_kessel_reserve_for_burner_limit_and_keeps_charge_pump_on():
    io_map = _io_map()
    app_config = _TestConfig(
        io_map,
        {
            "regelung": {"mischer_reserve_k": 5, "oelbrenner_unterstuetzung": True},
            "brauchwasser": {"soll_c": 55, "hysterese_k": 5, "kessel_reserve_k": 15, "sensor_max_c": 95},
        },
    )
    mqtt = type("Mqtt", (), {"demands": {}})()
    freigaben = Freigaben(
        sources={"oelbrenner": True, "wp1": False, "wp2": False, "bwwp": False},
        sinks={
            "brauchwasser": True,
            "fbh_eg": False,
            "klima_og": False,
            "nebengeb": False,
            "hk_backup": False,
            "pool": False,
        },
    )

    routing_state, bw_state, _brunnen, auto_do, auto_ao, _burner, _cooling = _compute_auto_outputs(
        app_config,
        mqtt,
        HardwareSnapshot(rtd={"RTD01": 60.0, "RTD03": 40.0}),
        FailsafeState(False, (), None),
        freigaben,
        ReglerParameter.from_settings(app_config.settings),
        False,
        False,
        0.0,
        False,
        False,
    )

    assert bw_state.active is True
    assert bw_state.kessel_reserve_k == 15.0
    assert routing_state.common_demands == ("brauchwasser",)
    assert routing_state.vl_soll == 70.0
    assert auto_do["DO01"] is True
    assert auto_do["DO02"] is True
    assert auto_ao["AO01"] == 0.0


def test_brauchwasser_can_load_with_heat_pump_when_oil_is_disabled():
    io_map = _io_map()
    app_config = _TestConfig(
        io_map,
        {
            "regelung": {"mischer_reserve_k": 5, "oelbrenner_unterstuetzung": True},
            "brauchwasser": {
                "soll_c": 55,
                "hysterese_k": 5,
                "kessel_reserve_k": 15,
                "ladeleistung_kw": 8,
                "sensor_max_c": 95,
            },
        },
    )
    mqtt = type("Mqtt", (), {"demands": {}})()
    freigaben = Freigaben(
        sources={"oelbrenner": False, "wp1": True, "wp2": False, "bwwp": False},
        sinks={
            "brauchwasser": True,
            "fbh_eg": False,
            "klima_og": False,
            "nebengeb": False,
            "hk_backup": False,
            "pool": False,
        },
    )

    routing_state, bw_state, _brunnen, auto_do, auto_ao, _burner, _cooling = _compute_auto_outputs(
        app_config,
        mqtt,
        HardwareSnapshot(rtd={"RTD01": 60.0, "RTD03": 40.0}),
        FailsafeState(False, (), None),
        freigaben,
        ReglerParameter.from_settings(app_config.settings),
        False,
        False,
        0.0,
        False,
        False,
    )

    assert bw_state.active is True
    assert routing_state.active_sources == ("wp1",)
    assert routing_state.vl_soll == 70.0
    assert auto_do["DO01"] is False
    assert auto_do["DO02"] is True
    assert auto_do["DO03"] is True
    assert auto_ao["AO01"] == 70.0


def test_brauchwasser_absence_block_removes_charge_from_common_heat():
    io_map = _io_map()
    app_config = _TestConfig(
        io_map,
        {
            "regelung": {"mischer_reserve_k": 5, "oelbrenner_unterstuetzung": True},
            "brauchwasser": {"soll_c": 55, "hysterese_k": 5, "kessel_reserve_k": 15, "sensor_max_c": 95},
        },
    )
    mqtt = type("Mqtt", (), {"demands": {}})()
    freigaben = Freigaben(
        sources={"oelbrenner": True, "wp1": False, "wp2": False, "bwwp": False},
        sinks={
            "brauchwasser": True,
            "fbh_eg": False,
            "klima_og": False,
            "nebengeb": False,
            "hk_backup": False,
            "pool": False,
        },
    )
    absence = BrauchwasserAbwesenheitState(
        enabled=True,
        mode="auto",
        house_occupied=False,
        allowed=False,
        blocked=True,
        reason="abwesend",
    )

    routing_state, bw_state, _brunnen, auto_do, _auto_ao, _burner, _cooling = _compute_auto_outputs(
        app_config,
        mqtt,
        HardwareSnapshot(rtd={"RTD01": 40.0, "RTD03": 40.0}),
        FailsafeState(False, (), None),
        freigaben,
        ReglerParameter.from_settings(app_config.settings),
        False,
        False,
        0.0,
        False,
        False,
        brauchwasser_abwesenheit_state=absence,
    )

    assert bw_state.active is False
    assert bw_state.reason == "abwesenheit_abwesend"
    assert routing_state.common_demands == ()
    assert auto_do["DO01"] is False
    assert auto_do["DO02"] is False
