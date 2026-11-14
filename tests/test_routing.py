from heizung.lib.failsafe import FailsafeState
from heizung.lib.freigaben import Freigaben
from heizung.lib.mqtt_bridge import Demand
from heizung.lib.routing import compute_routing


def test_pool_and_house_share_common_heat_loop():
    settings = {"regelung": {"mischer_reserve_k": 5}, "wp": {"parallel_ab_aktive_kreise": 2}}
    demands = {
        "fbh_eg": Demand(aktiv=True, vl_soll=35.0),
        "pool": Demand(aktiv=True, vl_soll=38.0),
    }

    state, do, ao = compute_routing(settings, demands, FailsafeState(False, (), None))

    assert state.common_active is True
    assert state.common_demands == ("fbh_eg", "pool")
    assert state.vl_soll == 43.0
    assert state.source_count == 2
    assert do["DO03"] is True
    assert do["DO04"] is True
    assert do["DO12"] is True
    assert do["DO19"] is True
    assert ao["AO01"] == 43.0
    assert ao["AO02"] == 43.0
    assert ao["AO08"] == 100.0


def test_single_common_demand_uses_one_heat_pump():
    state, do, ao = compute_routing(
        {"regelung": {"mischer_reserve_k": 5}, "wp": {"parallel_ab_aktive_kreise": 2}},
        {"nebengeb": Demand(aktiv=True, vl_soll=40.0)},
        FailsafeState(False, (), None),
    )

    assert state.source_count == 1
    assert do["DO03"] is True
    assert do["DO04"] is False
    assert do["DO14"] is True
    assert do["DO18"] is True
    assert ao["AO04"] == 100.0


def test_heat_demand_kw_decides_parallel_heat_pumps():
    settings = {
        "regelung": {"mischer_reserve_k": 5},
        "wp": {
            "parallel_ab_aktive_kreise": 2,
            "parallel_ab_pct": 80,
            "leistungskurve_kw": [
                {"aussen": -10, "kw": 12.0},
                {"aussen": 0, "kw": 16.0},
                {"aussen": 10, "kw": 18.0},
            ],
        },
    }

    state, do, ao = compute_routing(
        settings,
        {"fbh_eg": Demand(aktiv=True, vl_soll=35.0, leistung_kw=13.0)},
        FailsafeState(False, (), None),
        outside_temp_c=0.0,
    )

    assert state.source_count == 2
    assert state.heat_demand_kw == 13.0
    assert state.single_wp_available_kw == 16.0
    assert state.wp_parallel_threshold_kw == 12.8
    assert state.wp_count_reason == "waermebedarf_kw"
    assert do["DO03"] is True
    assert do["DO04"] is True
    assert ao["AO01"] == 40.0
    assert ao["AO02"] == 40.0


def test_heat_demand_kw_keeps_single_heat_pump_below_threshold():
    settings = {
        "regelung": {"mischer_reserve_k": 5},
        "wp": {
            "parallel_ab_aktive_kreise": 2,
            "parallel_ab_pct": 80,
            "leistungskurve_kw": [{"aussen": 0, "kw": 16.0}],
        },
    }

    state, do, ao = compute_routing(
        settings,
        {"fbh_eg": Demand(aktiv=True, vl_soll=35.0, leistung_kw=8.0)},
        FailsafeState(False, (), None),
        outside_temp_c=0.0,
    )

    assert state.source_count == 1
    assert state.wp_count_reason == "waermebedarf_kw"
    assert do["DO03"] is True
    assert do["DO04"] is False
    assert ao["AO01"] == 40.0
    assert ao["AO02"] == 0.0


def test_bwwp_stays_separate_from_common_loop():
    state, do, ao = compute_routing(
        {"wp": {"bwwp": {"soll_normal": 50}}},
        {"bwwp": Demand(aktiv=True, vl_soll=55.0)},
        FailsafeState(False, (), None),
    )

    assert state.common_active is False
    assert state.bwwp_active is True
    assert do["DO03"] is False
    assert do["DO02"] is False
    assert do["DO05"] is True
    assert ao["AO03"] == 55.0


def test_brauchwasser_uses_common_heat_loop_with_own_reserve():
    state, do, ao = compute_routing(
        {
            "regelung": {"mischer_reserve_k": 5},
            "brauchwasser": {"kessel_reserve_k": 15},
            "wp": {"parallel_ab_aktive_kreise": 2},
        },
        {"brauchwasser": Demand(aktiv=True, vl_soll=55.0, quelle="brauchwasser_regler", leistung_kw=8.0)},
        FailsafeState(False, (), None),
    )

    assert state.common_active is True
    assert state.common_demands == ("brauchwasser",)
    assert state.vl_soll == 70.0
    assert state.heat_demand_kw == 8.0
    assert state.bwwp_active is False
    assert do["DO03"] is True
    assert do["DO05"] is False
    assert ao["AO01"] == 70.0
    assert ao["AO03"] == 0.0


def test_failsafe_drives_common_loop_without_ha_demand():
    state, do, ao = compute_routing({}, {}, FailsafeState(True, ("mqtt_timeout",), 38.0))

    assert state.common_active is True
    assert state.failsafe_active is True
    assert state.vl_soll == 38.0
    assert do["DO03"] is True
    assert ao["AO01"] == 38.0


def test_disabled_sink_is_ignored():
    freigaben = Freigaben(
        sources={"oelbrenner": True, "wp1": True, "wp2": True, "bwwp": False},
        sinks={"fbh_eg": True, "pool": False, "nebengeb": False, "klima_og": False, "hk_backup": False},
    )

    state, do, ao = compute_routing(
        {"regelung": {"mischer_reserve_k": 5}},
        {"pool": Demand(aktiv=True, vl_soll=38.0)},
        FailsafeState(False, (), None),
        freigaben,
    )

    assert state.common_active is False
    assert state.common_demands == ()
    assert do["DO12"] is False
    assert ao["AO08"] == 0.0


def test_oil_can_run_while_heat_pumps_are_disabled():
    freigaben = Freigaben(
        sources={"oelbrenner": True, "wp1": False, "wp2": False, "bwwp": False},
        sinks={"fbh_eg": True, "pool": False, "nebengeb": False, "klima_og": False, "hk_backup": False},
    )

    state, do, ao = compute_routing(
        {"regelung": {"mischer_reserve_k": 5}},
        {"fbh_eg": Demand(aktiv=True, vl_soll=35.0)},
        FailsafeState(False, (), None),
        freigaben,
    )

    assert state.active_sources == ("oelbrenner",)
    assert do["DO01"] is True
    assert do["DO03"] is False
    assert do["DO04"] is False
    assert state.vl_soll == 40.0
    assert ao["AO01"] == 0.0
    assert ao["AO02"] == 0.0


def test_heat_pump_checkbox_adds_source_to_sequence():
    freigaben = Freigaben(
        sources={"oelbrenner": True, "wp1": True, "wp2": False, "bwwp": False},
        sinks={"fbh_eg": True, "pool": False, "nebengeb": False, "klima_og": False, "hk_backup": False},
    )

    state, do, ao = compute_routing(
        {"regelung": {"mischer_reserve_k": 5}},
        {"fbh_eg": Demand(aktiv=True, vl_soll=35.0)},
        FailsafeState(False, (), None),
        freigaben,
    )

    assert state.active_sources == ("oelbrenner", "wp1")
    assert do["DO01"] is True
    assert do["DO03"] is True
    assert do["DO04"] is False
    assert ao["AO01"] == 40.0
    assert ao["AO02"] == 0.0


def test_hk_backup_mixer_is_not_driven_on_main_controller():
    state, do, ao = compute_routing(
        {"regelung": {"mischer_reserve_k": 5}},
        {"hk_backup": Demand(aktiv=True, vl_soll=45.0)},
        FailsafeState(False, (), None),
    )

    assert state.common_active is True
    assert do["DO16"] is False
    assert do["DO17"] is False
    assert ao["AO05"] == 0.0


def test_sunex_bus_removes_legacy_outputs_but_preserves_mixers_and_demands():
    settings={"wp":{"interface":"sunex_bus","parallel_ab_aktive_kreise":1}}
    state, do, ao=compute_routing(settings, {"fbh_eg":Demand(aktiv=True,vl_soll=35)}, FailsafeState(False,(),None))
    assert not ({"DO03","DO04"} & do.keys())
    assert not ({"AO01","AO02"} & ao.keys())
    assert state.active_sources == ("oelbrenner","wp1","wp2")
    assert state.vl_soll == 40
    assert do['DO08'] and do['DO10']
    assert ao['AO06'] == ao['AO07'] == 100
    assert 'DO23' not in do  # Commissioning output is not tied to compressor demand.


def test_sunex_bus_failsafe_does_not_restore_legacy_outputs():
    _, do, ao=compute_routing({'wp':{'interface':'sunex_bus'}}, {}, FailsafeState(True,('mqtt_timeout',),38))
    assert not ({'DO03','DO04'} & do.keys())
    assert not ({'AO01','AO02'} & ao.keys())


def test_sunex_circulation_is_opt_in_and_independent_of_heat_requests():
    for failsafe in (FailsafeState(False,(),None), FailsafeState(True,('mqtt_timeout',),38)):
        for demands in ({}, {'fbh_eg':Demand(aktiv=True,vl_soll=35)}):
            settings={'wp':{'interface':'sunex_bus','umwaelzpumpe_dauerlauf':True}}
            _,do,_=compute_routing(settings,demands,failsafe)
            assert do['DO23'] is True
            assert not ({'DO03','DO04'} & do.keys())


def test_circulation_not_enabled_by_strings_or_legacy_interface():
    for interface,value in [('sunex_bus',False),('sunex_bus','false'),('legacy_io',True)]:
        _,do,_=compute_routing({'wp':{'interface':interface,'umwaelzpumpe_dauerlauf':value}},
                              {},FailsafeState(False,(),None))
        assert 'DO23' not in do
