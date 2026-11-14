from __future__ import annotations

from pathlib import Path

from heizung.lib.brauchwasser import compute_brauchwasser
from heizung.lib.brauchwasser_abwesenheit import BrauchwasserAbwesenheitManager
from heizung.lib.config import AppConfig, ChannelConfig, IoMap
from heizung.lib.freigaben import Freigaben
from heizung.lib.iohw import HardwareSnapshot
from heizung.lib.regler import ReglerParameter
from heizung.lib.state import StateStore


def _config(*, bwwp: bool = False, commissioned: bool = False) -> AppConfig:
    io_map = IoMap(
        revpi={},
        do={},
        di={},
        ai={},
        ao={},
        rtd={
            "RTD02": ChannelConfig("RTD02", "rtd", "RTDValue_2_i14", "bw_oben"),
            "RTD04": ChannelConfig("RTD04", "rtd", "RTDValue_2_i13", "bw_unten"),
        },
    )
    return AppConfig(
        root_dir=Path("."),
        config_dir=Path("config"),
        io_map=io_map,
        settings={
            "brauchwasser": {
                "system": "bwwp" if bwwp else "bestand",
                "sensor_max_c": 95,
                "bwwp": {
                    "inbetriebgenommen": commissioned,
                    "zentral_start_c": 40,
                    "zentral_stop_c": 48,
                    "heizstab_start_c": 44,
                    "heizstab_notfall_ohne_pv": False,
                    "heizstab_notfall_c": 35,
                },
            }
        },
        mqtt={},
        modbus_map={},
    )


def _freigaben(
    enabled: bool = True,
    oel: bool = True,
    wp1: bool = False,
    wp2: bool = False,
    bwwp: bool = False,
) -> Freigaben:
    return Freigaben(
        sources={"oelbrenner": oel, "wp1": wp1, "wp2": wp2, "bwwp": bwwp},
        sinks={
            "brauchwasser": enabled,
            "fbh_eg": True,
            "klima_og": False,
            "nebengeb": False,
            "hk_backup": False,
            "pool": False,
        },
    )


def _regler() -> ReglerParameter:
    return ReglerParameter(brauchwasser_soll_c=50.0, brauchwasser_hysterese_k=5.0, brauchwasser_kessel_reserve_k=15.0)


def _snapshot(temp_oben: float | None) -> HardwareSnapshot:
    rtd = {}
    if temp_oben is not None:
        rtd["RTD02"] = temp_oben
    rtd["RTD04"] = 42.0
    return HardwareSnapshot(di={}, do={}, ai={}, ao={}, rtd=rtd)


def test_brauchwasser_starts_below_hysteresis_threshold():
    state = compute_brauchwasser(_config(), _snapshot(44.9), _freigaben(), _regler(), previous_active=False)

    assert state.active is True
    assert state.reason == "unter_einschaltschwelle"
    assert state.kessel_reserve_k == 15.0


def test_brauchwasser_holds_until_soll_is_reached():
    state = compute_brauchwasser(_config(), _snapshot(49.9), _freigaben(), _regler(), previous_active=True)

    assert state.active is True
    assert state.reason == "hysterese_halten"


def test_brauchwasser_stops_at_soll():
    state = compute_brauchwasser(_config(), _snapshot(50.0), _freigaben(), _regler(), previous_active=True)

    assert state.active is False
    assert state.reason == "soll_erreicht"


def test_brauchwasser_freigabe_disables_loading():
    state = compute_brauchwasser(_config(), _snapshot(30.0), _freigaben(enabled=False), _regler(), previous_active=True)

    assert state.active is False
    assert state.reason == "freigabe_aus"


def test_brauchwasser_loading_is_not_tied_to_oil_burner_source():
    state = compute_brauchwasser(
        _config(),
        _snapshot(44.9),
        _freigaben(oel=False, wp1=True),
        _regler(),
        previous_active=False,
    )

    assert state.active is True
    assert state.reason == "unter_einschaltschwelle"
    assert state.quelle == "gesamtwaermekreis"


def test_invalid_top_sensor_disables_loading():
    state = compute_brauchwasser(_config(), _snapshot(850.0), _freigaben(), _regler(), previous_active=True)

    assert state.active is False
    assert state.reason == "sensor_bw_oben_ungueltig"


def test_bwwp_requires_explicit_commissioning_gate():
    state = compute_brauchwasser(
        _config(bwwp=True, commissioned=False),
        _snapshot(30.0),
        _freigaben(bwwp=True),
        _regler(),
        previous_active=False,
        pv_ueberschuss=True,
    )

    assert state.enabled is False
    assert state.active is False
    assert state.bwwp_wp_request is False
    assert state.bwwp_heater_request is False
    assert state.reason == "bwwp_nicht_inbetriebgenommen"


def test_bwwp_source_release_blocks_both_external_contacts():
    state = compute_brauchwasser(
        _config(bwwp=True, commissioned=True),
        _snapshot(30.0),
        _freigaben(bwwp=False),
        _regler(),
        previous_active=False,
        pv_ueberschuss=True,
    )

    assert state.enabled is False
    assert state.bwwp_wp_request is False
    assert state.bwwp_heater_request is False
    assert state.reason == "freigabe_bwwp_aus"


def test_bwwp_requests_heat_pump_without_central_support_above_start_threshold():
    state = compute_brauchwasser(
        _config(bwwp=True, commissioned=True),
        _snapshot(49.0),
        _freigaben(bwwp=True),
        _regler(),
        previous_active=False,
    )

    assert state.enabled is True
    assert state.active is False
    assert state.bwwp_wp_request is True
    assert state.bwwp_heater_request is False
    assert state.reason == "bwwp_wp_anforderung"


def test_bwwp_heater_contact_is_only_requested_with_pv_surplus_by_default():
    without_pv = compute_brauchwasser(
        _config(bwwp=True, commissioned=True),
        _snapshot(43.0),
        _freigaben(bwwp=True),
        _regler(),
        previous_active=False,
        pv_ueberschuss=False,
    )
    with_pv = compute_brauchwasser(
        _config(bwwp=True, commissioned=True),
        _snapshot(43.0),
        _freigaben(bwwp=True),
        _regler(),
        previous_active=False,
        pv_ueberschuss=True,
    )

    assert without_pv.bwwp_wp_request is True
    assert without_pv.bwwp_heater_request is False
    assert with_pv.bwwp_wp_request is True
    assert with_pv.bwwp_heater_request is True
    assert with_pv.reason == "bwwp_heizstab_pv"


def test_bwwp_central_support_starts_low_and_holds_until_stop_threshold():
    start = compute_brauchwasser(
        _config(bwwp=True, commissioned=True),
        _snapshot(39.0),
        _freigaben(bwwp=True),
        _regler(),
        previous_active=False,
    )
    hold = compute_brauchwasser(
        _config(bwwp=True, commissioned=True),
        _snapshot(45.0),
        _freigaben(bwwp=True),
        _regler(),
        previous_active=True,
    )
    stop = compute_brauchwasser(
        _config(bwwp=True, commissioned=True),
        _snapshot(48.0),
        _freigaben(bwwp=True),
        _regler(),
        previous_active=True,
    )

    assert start.active is True
    assert start.reason == "bwwp_zentral_start"
    assert hold.active is True
    assert hold.reason == "bwwp_zentral_halten"
    assert stop.active is False
    assert stop.bwwp_wp_request is True


def test_bwwp_vaillant_heat_request_output_is_diagnostic_only():
    state = compute_brauchwasser(
        _config(bwwp=True, commissioned=True),
        _snapshot(49.0),
        _freigaben(bwwp=True),
        _regler(),
        previous_active=False,
        external_heat_request=True,
    )

    assert state.bwwp_external_heat_request is True
    assert state.active is False
    assert state.reason == "bwwp_wp_anforderung"


def test_bwwp_invalid_sensor_drops_all_requests():
    state = compute_brauchwasser(
        _config(bwwp=True, commissioned=True),
        _snapshot(850.0),
        _freigaben(bwwp=True),
        _regler(),
        previous_active=True,
        pv_ueberschuss=True,
    )

    assert state.active is False
    assert state.bwwp_wp_request is False
    assert state.bwwp_heater_request is False
    assert state.reason == "sensor_bw_oben_ungueltig"


def test_brauchwasser_absence_mode_blocks_only_when_away_in_auto(tmp_path):
    manager = BrauchwasserAbwesenheitManager(StateStore(tmp_path / "bw_absence.json"))

    away = manager.state_for(False)
    home = manager.state_for(True)
    unknown = manager.state_for(None)

    assert away.allowed is False
    assert away.reason == "abwesend"
    assert home.allowed is True
    assert unknown.allowed is True
    assert unknown.reason == "anwesenheit_unbekannt_fail_open"


def test_brauchwasser_absence_mode_persists_manual_override(tmp_path):
    store = StateStore(tmp_path / "bw_absence.json")
    manager = BrauchwasserAbwesenheitManager(store)

    assert manager.set_mode("Fest aus") is True
    assert manager.state_for(True).allowed is False

    reloaded = BrauchwasserAbwesenheitManager(store)
    assert reloaded.mode == "force_off"
    assert reloaded.state_for(True).reason == "fest_aus"
