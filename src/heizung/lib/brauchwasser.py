"""Brauchwasser-Regelung fuer Bestandsspeicher und aroSTOR BWWP."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .config import AppConfig
from .freigaben import Freigaben
from .iohw import HardwareSnapshot
from .regler import ReglerParameter


@dataclass(frozen=True)
class BrauchwasserState:
    enabled: bool
    active: bool
    temp_oben_c: float | None
    temp_unten_c: float | None
    soll_c: float
    hysterese_k: float
    kessel_reserve_k: float
    einschalt_c: float
    reason: str
    quelle: str
    system_mode: str = "bestand"
    commissioned: bool = False
    bwwp_wp_request: bool = False
    bwwp_heater_request: bool = False
    bwwp_external_heat_request: bool | None = None

    def as_payload(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "active": self.active,
            "temp_oben_c": self.temp_oben_c,
            "temp_unten_c": self.temp_unten_c,
            "soll_c": self.soll_c,
            "hysterese_k": self.hysterese_k,
            "kessel_reserve_k": self.kessel_reserve_k,
            "einschalt_c": self.einschalt_c,
            "reason": self.reason,
            "quelle": self.quelle,
            "system_mode": self.system_mode,
            "commissioned": self.commissioned,
            "bwwp_wp_request": self.bwwp_wp_request,
            "bwwp_heater_request": self.bwwp_heater_request,
            "bwwp_external_heat_request": self.bwwp_external_heat_request,
        }


def compute_brauchwasser(
    app_config: AppConfig,
    snapshot: HardwareSnapshot,
    freigaben: Freigaben,
    regler: ReglerParameter,
    previous_active: bool,
    pv_ueberschuss: bool = False,
    external_heat_request: bool | None = None,
) -> BrauchwasserState:
    """Berechnet die alte Speicherladung oder die fuehrende aroSTOR-Regelung."""

    system_mode = str(app_config.setting("brauchwasser.system", "bestand")).strip().lower()
    if system_mode == "bwwp":
        return _compute_bwwp(
            app_config,
            snapshot,
            freigaben,
            regler,
            previous_active,
            pv_ueberschuss,
            external_heat_request,
        )

    enabled = freigaben.sink_enabled("brauchwasser")
    soll_c = float(regler.brauchwasser_soll_c)
    hysterese_k = float(regler.brauchwasser_hysterese_k)
    kessel_reserve_k = float(regler.brauchwasser_kessel_reserve_k)
    einschalt_c = soll_c - hysterese_k
    temp_oben = _sensor_value_by_component(app_config, snapshot, "bw_oben")
    temp_unten = _sensor_value_by_component(app_config, snapshot, "bw_unten")
    min_c = float(app_config.setting("brauchwasser.sensor_min_c", -20.0))
    max_c = float(app_config.setting("brauchwasser.sensor_max_c", 95.0))

    active = False
    reason = "warte"
    if not enabled:
        reason = "freigabe_aus"
    elif not _valid_temp(temp_oben, min_c, max_c):
        reason = "sensor_bw_oben_ungueltig"
    elif previous_active and temp_oben < soll_c:
        active = True
        reason = "hysterese_halten"
    elif temp_oben <= einschalt_c:
        active = True
        reason = "unter_einschaltschwelle"
    elif temp_oben >= soll_c:
        reason = "soll_erreicht"

    return BrauchwasserState(
        enabled=enabled,
        active=active,
        temp_oben_c=temp_oben,
        temp_unten_c=temp_unten,
        soll_c=soll_c,
        hysterese_k=hysterese_k,
        kessel_reserve_k=kessel_reserve_k,
        einschalt_c=einschalt_c,
        reason=reason,
        quelle="gesamtwaermekreis",
        system_mode="bestand",
    )


def _compute_bwwp(
    app_config: AppConfig,
    snapshot: HardwareSnapshot,
    freigaben: Freigaben,
    regler: ReglerParameter,
    previous_central_active: bool,
    pv_ueberschuss: bool,
    external_heat_request: bool | None,
) -> BrauchwasserState:
    """Fuehrende Anlagenregelung fuer die Vaillant aroSTOR VWL BM 290/4.

    Die Vaillant-Elektronik behaelt nur die geraeteinternen Schutzfunktionen.
    Kontakt 1 fordert die Waermepumpe, Kontakt 2 Waermepumpe plus Heizstab an.
    Die Zentralheizung wird ausschliesslich aus unseren Speicherfuehlern
    angefordert; Klemme 14/15 ist nur eine Diagnose-Rueckmeldung.
    """

    sink_enabled = freigaben.sink_enabled("brauchwasser")
    source_enabled = freigaben.source_enabled("bwwp")
    commissioned = bool(app_config.setting("brauchwasser.bwwp.inbetriebgenommen", False))
    enabled = sink_enabled and source_enabled and commissioned
    soll_c = float(regler.brauchwasser_soll_c)
    hysterese_k = float(regler.brauchwasser_hysterese_k)
    kessel_reserve_k = float(regler.brauchwasser_kessel_reserve_k)
    central_start_c = float(app_config.setting("brauchwasser.bwwp.zentral_start_c", soll_c - 10.0))
    central_stop_c = float(app_config.setting("brauchwasser.bwwp.zentral_stop_c", soll_c - 2.0))
    heater_start_c = float(app_config.setting("brauchwasser.bwwp.heizstab_start_c", soll_c - 6.0))
    heater_emergency_c = float(app_config.setting("brauchwasser.bwwp.heizstab_notfall_c", 35.0))
    heater_without_pv = bool(app_config.setting("brauchwasser.bwwp.heizstab_notfall_ohne_pv", False))
    temp_oben = _sensor_value_by_component(app_config, snapshot, "bw_oben")
    temp_unten = _sensor_value_by_component(app_config, snapshot, "bw_unten")
    min_c = float(app_config.setting("brauchwasser.sensor_min_c", -20.0))
    max_c = float(app_config.setting("brauchwasser.sensor_max_c", 95.0))

    central_active = False
    wp_request = False
    heater_request = False
    reason = "bwwp_warte"
    if not commissioned:
        reason = "bwwp_nicht_inbetriebgenommen"
    elif not sink_enabled:
        reason = "freigabe_brauchwasser_aus"
    elif not source_enabled:
        reason = "freigabe_bwwp_aus"
    elif not _valid_temp(temp_oben, min_c, max_c):
        reason = "sensor_bw_oben_ungueltig"
    else:
        # Kontakt 1 ist die normale, von uns gefuehrte BWWP-Anforderung. Die
        # aroSTOR taktet Kompressor und Schutzzeiten weiterhin geraeteintern.
        wp_request = temp_oben < soll_c
        if previous_central_active and temp_oben < central_stop_c:
            central_active = True
            reason = "bwwp_zentral_halten"
        elif temp_oben <= central_start_c:
            central_active = True
            reason = "bwwp_zentral_start"
        elif wp_request:
            reason = "bwwp_wp_anforderung"
        else:
            reason = "bwwp_soll_erreicht"

        heater_request = bool(
            wp_request
            and (
                (pv_ueberschuss and temp_oben <= heater_start_c)
                or (heater_without_pv and temp_oben <= heater_emergency_c)
            )
        )
        if heater_request:
            reason = "bwwp_heizstab_pv" if pv_ueberschuss else "bwwp_heizstab_notfall"

    return BrauchwasserState(
        enabled=enabled,
        active=central_active,
        temp_oben_c=temp_oben,
        temp_unten_c=temp_unten,
        soll_c=soll_c,
        hysterese_k=hysterese_k,
        kessel_reserve_k=kessel_reserve_k,
        einschalt_c=central_start_c,
        reason=reason,
        quelle="bwwp_fuehrungsregler",
        system_mode="bwwp",
        commissioned=commissioned,
        bwwp_wp_request=wp_request,
        bwwp_heater_request=heater_request,
        bwwp_external_heat_request=external_heat_request,
    )


def _sensor_value_by_component(app_config: AppConfig, snapshot: HardwareSnapshot, component: str) -> float | None:
    for channel_id, channel in app_config.io_map.rtd.items():
        if channel.komponente == component:
            return snapshot.rtd.get(channel_id)
    for channel_id, channel in app_config.io_map.ai.items():
        if channel.komponente == component:
            return snapshot.ai.get(channel_id)
    return None


def _valid_temp(value: float | None, min_c: float, max_c: float) -> bool:
    return value is not None and min_c <= value <= max_c
