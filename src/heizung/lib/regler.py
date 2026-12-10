"""Persistente Reglerparameter, die live per MQTT/HA geaendert werden."""

from __future__ import annotations

from copy import deepcopy
import math
from dataclasses import dataclass
from typing import Any

from .pool_storage import POOL_STORAGE_MODES
from .state import StateStore


@dataclass
class ReglerParameter:
    store: StateStore | None = None
    mischer_reserve_k: float = 5.0
    wp_parallel_ab_aktive_kreise: int = 2
    brauchwasser_soll_c: float = 50.0
    brauchwasser_hysterese_k: float = 5.0
    brauchwasser_kessel_reserve_k: float = 15.0
    pool_zieltemperatur_c: float = 35.0
    pool_speicher_modus: str = "Hand"
    pool_speicher_max_c: float = 55.0
    pool_speicher_verstaerkung: float = 10.0
    pool_heizung_hysterese_k: float = 0.5
    pool_heizung_vl_min_c: float = 38.0
    pool_heizung_vl_max_c: float = 50.0
    pool_heizung_vl_basis_delta_k: float = 3.0
    pool_heizung_vl_verstaerkung: float = 2.0
    brunnen_min_druck_bar: float = 2.2
    brunnen_max_druck_bar: float = 4.2
    brunnen_regeldruck_bar: float = 3.2
    brunnen_fu_start_pct: float = 35.0
    brunnen_fu_max_pct: float = 100.0
    brunnen_kp_pct_pro_bar: float = 35.0
    brunnen_fu_ramp_up_pct_s: float = 80.0
    brunnen_fu_ramp_down_pct_s: float = 160.0
    brunnen_fu_stop_ramp_down_pct_s: float = 25.0
    brunnen_flow_min_l_min: float = 0.2
    brunnen_flow_timeout_s: float = 120.0
    brunnen_flow_stop_tolerance_bar: float = 0.2
    pool_nachspeisung_testmodus: int = 1
    pool_nachspeisung_start_hour: int = 2
    pool_nachspeisung_end_hour: int = 8
    pool_nachspeisung_delay_s: float = 30.0
    pool_nachspeisung_close_delay_s: float = 10.0
    pool_nachspeisung_meter_settle_s: float = 120.0
    pool_nachspeisung_max_fill_s: float = 3600.0
    pool_flockung_tagesdosis_ml: float = 36.0
    pool_flockung_start_hour: int = 2
    pool_flockung_ml_pro_l_frischwasser: float = 0.1
    pool_flockung_nachdosierung_min_l: float = 50.0
    pool_flockung_pumpe_ml_min: float = 133.33
    pool_flockung_kanister_ml: float = 5000.0
    pool_flockung_warnung_ml: float = 750.0
    pool_flockung_kritisch_ml: float = 250.0

    @classmethod
    def from_settings(cls, settings: dict[str, Any], store: StateStore | None = None) -> "ReglerParameter":
        regler = cls(
            store=store,
            mischer_reserve_k=float(_setting(settings, "regelung.mischer_reserve_k", 5.0)),
            wp_parallel_ab_aktive_kreise=int(_setting(settings, "wp.parallel_ab_aktive_kreise", 2)),
            brauchwasser_soll_c=float(_setting(settings, "brauchwasser.soll_c", 50.0)),
            brauchwasser_hysterese_k=float(_setting(settings, "brauchwasser.hysterese_k", 5.0)),
            brauchwasser_kessel_reserve_k=float(_setting(settings, "brauchwasser.kessel_reserve_k", 15.0)),
            pool_zieltemperatur_c=float(_setting(settings, "pool.zieltemperatur_c", _setting(settings, "pool.soll_winter", 35.0))),
            pool_speicher_modus=str(_setting(settings, "pool.speicher_modus", "Hand")),
            pool_speicher_max_c=float(_setting(settings, "pool.speicher_max_c", 55.0)),
            pool_speicher_verstaerkung=float(_setting(settings, "pool.speicher_verstaerkung", 10.0)),
            pool_heizung_hysterese_k=float(_setting(settings, "pool.heizung_hysterese_k", 0.5)),
            pool_heizung_vl_min_c=float(_setting(settings, "pool.heizung_vl_min_c", 38.0)),
            pool_heizung_vl_max_c=float(_setting(settings, "pool.heizung_vl_max_c", 50.0)),
            pool_heizung_vl_basis_delta_k=float(_setting(settings, "pool.heizung_vl_basis_delta_k", 3.0)),
            pool_heizung_vl_verstaerkung=float(_setting(settings, "pool.heizung_vl_verstaerkung", 2.0)),
            brunnen_min_druck_bar=float(_setting(settings, "brunnen.min_druck_bar", 2.2)),
            brunnen_max_druck_bar=float(_setting(settings, "brunnen.max_druck_bar", 4.2)),
            brunnen_regeldruck_bar=float(_setting(settings, "brunnen.regeldruck_bar", 3.2)),
            brunnen_fu_start_pct=float(_setting(settings, "brunnen.fu_start_pct", 35.0)),
            brunnen_fu_max_pct=float(_setting(settings, "brunnen.fu_max_pct", 100.0)),
            brunnen_kp_pct_pro_bar=float(_setting(settings, "brunnen.kp_pct_pro_bar", 35.0)),
            brunnen_fu_ramp_up_pct_s=float(_setting(settings, "brunnen.fu_ramp_up_pct_s", 80.0)),
            brunnen_fu_ramp_down_pct_s=float(_setting(settings, "brunnen.fu_ramp_down_pct_s", 160.0)),
            brunnen_fu_stop_ramp_down_pct_s=float(_setting(settings, "brunnen.fu_stop_ramp_down_pct_s", 25.0)),
            brunnen_flow_min_l_min=float(_setting(settings, "brunnen.flow_min_l_min", 0.2)),
            brunnen_flow_timeout_s=float(_setting(settings, "brunnen.flow_timeout_s", 120.0)),
            brunnen_flow_stop_tolerance_bar=float(_setting(settings, "brunnen.flow_stop_regeldruck_tolerance_bar", 0.2)),
            pool_nachspeisung_testmodus=int(_setting(settings, "pool_nachspeisung.testmodus", 1)),
            pool_nachspeisung_start_hour=int(_setting(settings, "pool_nachspeisung.start_hour", 2)),
            pool_nachspeisung_end_hour=int(_setting(settings, "pool_nachspeisung.end_hour", 8)),
            pool_nachspeisung_delay_s=float(_setting(settings, "pool_nachspeisung.delay_s", 30.0)),
            pool_nachspeisung_close_delay_s=float(_setting(settings, "pool_nachspeisung.close_delay_s", 10.0)),
            pool_nachspeisung_meter_settle_s=float(_setting(settings, "pool_nachspeisung.meter_settle_s", 120.0)),
            pool_nachspeisung_max_fill_s=float(_setting(settings, "pool_nachspeisung.max_fill_s", 3600.0)),
            pool_flockung_tagesdosis_ml=float(_setting(settings, "pool_flockung.tagesdosis_ml", 36.0)),
            pool_flockung_start_hour=int(_setting(settings, "pool_flockung.start_hour", 2)),
            pool_flockung_ml_pro_l_frischwasser=float(_setting(settings, "pool_flockung.ml_pro_l_frischwasser", 0.1)),
            pool_flockung_nachdosierung_min_l=float(_setting(settings, "pool_flockung.nachdosierung_min_l", 50.0)),
            pool_flockung_pumpe_ml_min=float(_setting(settings, "pool_flockung.pumpe_ml_min", 133.33)),
            pool_flockung_kanister_ml=float(_setting(settings, "pool_flockung.kanister_ml", 5000.0)),
            pool_flockung_warnung_ml=float(_setting(settings, "pool_flockung.warnung_ml", 750.0)),
            pool_flockung_kritisch_ml=float(_setting(settings, "pool_flockung.kritisch_ml", 250.0)),
        )
        if store is not None:
            regler._apply_saved(store.load())
        return regler

    def set(self, name: str, value: Any) -> bool:
        if name == "pool_speicher_modus":
            if str(value) not in POOL_STORAGE_MODES:
                return False
            self.pool_speicher_modus = str(value)
        elif name in {"pool_speicher_max_c", "pool_speicher_verstaerkung"}:
            number = float(str(value).replace(",", "."))
            if not math.isfinite(number):
                return False
            low, high = (35.0, 70.0) if name == "pool_speicher_max_c" else (0.0, 20.0)
            setattr(self, name, max(low, min(high, number)))
        elif name == "mischer_reserve_k":
            self.mischer_reserve_k = max(0.0, min(15.0, float(str(value).replace(",", "."))))
        elif name == "wp_parallel_ab_aktive_kreise":
            self.wp_parallel_ab_aktive_kreise = max(1, min(10, int(float(str(value).replace(",", ".")))))
        elif name == "brauchwasser_soll_c":
            self.brauchwasser_soll_c = max(30.0, min(70.0, float(str(value).replace(",", "."))))
        elif name == "brauchwasser_hysterese_k":
            self.brauchwasser_hysterese_k = max(1.0, min(20.0, float(str(value).replace(",", "."))))
        elif name == "brauchwasser_kessel_reserve_k":
            self.brauchwasser_kessel_reserve_k = max(0.0, min(30.0, float(str(value).replace(",", "."))))
        elif name == "pool_zieltemperatur_c":
            self.pool_zieltemperatur_c = max(5.0, min(40.0, float(str(value).replace(",", "."))))
        elif name == "pool_heizung_hysterese_k":
            self.pool_heizung_hysterese_k = max(0.1, min(5.0, float(str(value).replace(",", "."))))
        elif name == "pool_heizung_vl_min_c":
            self.pool_heizung_vl_min_c = max(15.0, min(60.0, float(str(value).replace(",", "."))))
            self.pool_heizung_vl_max_c = max(self.pool_heizung_vl_min_c, self.pool_heizung_vl_max_c)
        elif name == "pool_heizung_vl_max_c":
            self.pool_heizung_vl_max_c = max(
                self.pool_heizung_vl_min_c,
                min(65.0, float(str(value).replace(",", "."))),
            )
        elif name == "pool_heizung_vl_basis_delta_k":
            self.pool_heizung_vl_basis_delta_k = max(0.0, min(20.0, float(str(value).replace(",", "."))))
        elif name == "pool_heizung_vl_verstaerkung":
            self.pool_heizung_vl_verstaerkung = max(0.0, min(10.0, float(str(value).replace(",", "."))))
        elif name == "brunnen_min_druck_bar":
            self.brunnen_min_druck_bar = max(0.0, min(9.5, float(str(value).replace(",", "."))))
            if self.brunnen_max_druck_bar <= self.brunnen_min_druck_bar:
                self.brunnen_max_druck_bar = min(10.0, self.brunnen_min_druck_bar + 0.2)
            self.brunnen_regeldruck_bar = max(
                self.brunnen_min_druck_bar,
                min(self.brunnen_max_druck_bar, self.brunnen_regeldruck_bar),
            )
        elif name == "brunnen_max_druck_bar":
            self.brunnen_max_druck_bar = max(0.2, min(10.0, float(str(value).replace(",", "."))))
            if self.brunnen_max_druck_bar <= self.brunnen_min_druck_bar:
                self.brunnen_min_druck_bar = max(0.0, self.brunnen_max_druck_bar - 0.2)
            self.brunnen_regeldruck_bar = max(
                self.brunnen_min_druck_bar,
                min(self.brunnen_max_druck_bar, self.brunnen_regeldruck_bar),
            )
        elif name == "brunnen_regeldruck_bar":
            value_float = float(str(value).replace(",", "."))
            self.brunnen_regeldruck_bar = max(self.brunnen_min_druck_bar, min(self.brunnen_max_druck_bar, value_float))
        elif name == "brunnen_fu_start_pct":
            self.brunnen_fu_start_pct = max(0.0, min(100.0, float(str(value).replace(",", "."))))
        elif name == "brunnen_fu_max_pct":
            self.brunnen_fu_max_pct = max(0.0, min(100.0, float(str(value).replace(",", "."))))
        elif name == "brunnen_kp_pct_pro_bar":
            self.brunnen_kp_pct_pro_bar = max(0.0, min(200.0, float(str(value).replace(",", "."))))
        elif name == "brunnen_fu_ramp_up_pct_s":
            self.brunnen_fu_ramp_up_pct_s = max(1.0, min(500.0, float(str(value).replace(",", "."))))
        elif name == "brunnen_fu_ramp_down_pct_s":
            self.brunnen_fu_ramp_down_pct_s = max(1.0, min(1000.0, float(str(value).replace(",", "."))))
        elif name == "brunnen_fu_stop_ramp_down_pct_s":
            self.brunnen_fu_stop_ramp_down_pct_s = max(1.0, min(500.0, float(str(value).replace(",", "."))))
        elif name == "brunnen_flow_min_l_min":
            self.brunnen_flow_min_l_min = max(0.0, min(20.0, float(str(value).replace(",", "."))))
        elif name == "brunnen_flow_timeout_s":
            self.brunnen_flow_timeout_s = max(10.0, min(1800.0, float(str(value).replace(",", "."))))
        elif name == "brunnen_flow_stop_tolerance_bar":
            self.brunnen_flow_stop_tolerance_bar = max(0.0, min(2.0, float(str(value).replace(",", "."))))
        elif name == "pool_nachspeisung_testmodus":
            self.pool_nachspeisung_testmodus = 1 if _as_bool(value) else 0
        elif name == "pool_nachspeisung_start_hour":
            self.pool_nachspeisung_start_hour = max(0, min(23, int(float(str(value).replace(",", ".")))))
        elif name == "pool_nachspeisung_end_hour":
            self.pool_nachspeisung_end_hour = max(0, min(23, int(float(str(value).replace(",", ".")))))
        elif name == "pool_nachspeisung_delay_s":
            self.pool_nachspeisung_delay_s = max(0.0, min(86400.0, float(str(value).replace(",", "."))))
        elif name == "pool_nachspeisung_close_delay_s":
            self.pool_nachspeisung_close_delay_s = max(0.0, min(600.0, float(str(value).replace(",", "."))))
        elif name == "pool_nachspeisung_meter_settle_s":
            self.pool_nachspeisung_meter_settle_s = max(0.0, min(1800.0, float(str(value).replace(",", "."))))
        elif name == "pool_nachspeisung_max_fill_s":
            self.pool_nachspeisung_max_fill_s = max(30.0, min(21600.0, float(str(value).replace(",", "."))))
        elif name == "pool_flockung_tagesdosis_ml":
            self.pool_flockung_tagesdosis_ml = max(0.0, min(5000.0, float(str(value).replace(",", "."))))
        elif name == "pool_flockung_start_hour":
            self.pool_flockung_start_hour = max(0, min(23, int(float(str(value).replace(",", ".")))))
        elif name == "pool_flockung_ml_pro_l_frischwasser":
            self.pool_flockung_ml_pro_l_frischwasser = max(0.0, min(100.0, float(str(value).replace(",", "."))))
        elif name == "pool_flockung_nachdosierung_min_l":
            self.pool_flockung_nachdosierung_min_l = max(1.0, min(10000.0, float(str(value).replace(",", "."))))
        elif name == "pool_flockung_pumpe_ml_min":
            self.pool_flockung_pumpe_ml_min = max(0.1, min(1000.0, float(str(value).replace(",", "."))))
        elif name == "pool_flockung_kanister_ml":
            self.pool_flockung_kanister_ml = max(100.0, min(50000.0, float(str(value).replace(",", "."))))
        elif name == "pool_flockung_warnung_ml":
            self.pool_flockung_warnung_ml = max(0.0, min(50000.0, float(str(value).replace(",", "."))))
        elif name == "pool_flockung_kritisch_ml":
            self.pool_flockung_kritisch_ml = max(0.0, min(50000.0, float(str(value).replace(",", "."))))
        else:
            return False
        self.save()
        return True

    def as_settings(self, base: dict[str, Any]) -> dict[str, Any]:
        settings = deepcopy(base)
        settings.setdefault("regelung", {})["mischer_reserve_k"] = self.mischer_reserve_k
        settings.setdefault("wp", {})["parallel_ab_aktive_kreise"] = self.wp_parallel_ab_aktive_kreise
        settings.setdefault("brauchwasser", {})["soll_c"] = self.brauchwasser_soll_c
        settings.setdefault("brauchwasser", {})["hysterese_k"] = self.brauchwasser_hysterese_k
        settings.setdefault("brauchwasser", {})["kessel_reserve_k"] = self.brauchwasser_kessel_reserve_k
        settings.setdefault("pool", {})["zieltemperatur_c"] = self.pool_zieltemperatur_c
        settings.setdefault("pool", {})["heizung_hysterese_k"] = self.pool_heizung_hysterese_k
        settings["pool"]["speicher_modus"] = self.pool_speicher_modus
        settings["pool"]["speicher_max_c"] = self.pool_speicher_max_c
        settings["pool"]["speicher_verstaerkung"] = self.pool_speicher_verstaerkung
        settings.setdefault("pool", {})["heizung_vl_min_c"] = self.pool_heizung_vl_min_c
        settings.setdefault("pool", {})["heizung_vl_max_c"] = self.pool_heizung_vl_max_c
        settings.setdefault("pool", {})["heizung_vl_basis_delta_k"] = self.pool_heizung_vl_basis_delta_k
        settings.setdefault("pool", {})["heizung_vl_verstaerkung"] = self.pool_heizung_vl_verstaerkung
        settings.setdefault("brunnen", {})["min_druck_bar"] = self.brunnen_min_druck_bar
        settings.setdefault("brunnen", {})["max_druck_bar"] = self.brunnen_max_druck_bar
        settings.setdefault("brunnen", {})["regeldruck_bar"] = self.brunnen_regeldruck_bar
        settings.setdefault("brunnen", {})["fu_start_pct"] = self.brunnen_fu_start_pct
        settings.setdefault("brunnen", {})["fu_max_pct"] = self.brunnen_fu_max_pct
        settings.setdefault("brunnen", {})["kp_pct_pro_bar"] = self.brunnen_kp_pct_pro_bar
        settings.setdefault("brunnen", {})["fu_ramp_up_pct_s"] = self.brunnen_fu_ramp_up_pct_s
        settings.setdefault("brunnen", {})["fu_ramp_down_pct_s"] = self.brunnen_fu_ramp_down_pct_s
        settings.setdefault("brunnen", {})["fu_stop_ramp_down_pct_s"] = self.brunnen_fu_stop_ramp_down_pct_s
        settings.setdefault("brunnen", {})["flow_min_l_min"] = self.brunnen_flow_min_l_min
        settings.setdefault("brunnen", {})["flow_timeout_s"] = self.brunnen_flow_timeout_s
        settings.setdefault("brunnen", {})[
            "flow_stop_regeldruck_tolerance_bar"
        ] = self.brunnen_flow_stop_tolerance_bar
        settings.setdefault("pool_nachspeisung", {})["testmodus"] = self.pool_nachspeisung_testmodus
        settings.setdefault("pool_nachspeisung", {})["start_hour"] = self.pool_nachspeisung_start_hour
        settings.setdefault("pool_nachspeisung", {})["end_hour"] = self.pool_nachspeisung_end_hour
        settings.setdefault("pool_nachspeisung", {})["delay_s"] = self.pool_nachspeisung_delay_s
        settings.setdefault("pool_nachspeisung", {})["close_delay_s"] = self.pool_nachspeisung_close_delay_s
        settings.setdefault("pool_nachspeisung", {})["meter_settle_s"] = self.pool_nachspeisung_meter_settle_s
        settings.setdefault("pool_nachspeisung", {})["max_fill_s"] = self.pool_nachspeisung_max_fill_s
        settings.setdefault("pool_flockung", {})["tagesdosis_ml"] = self.pool_flockung_tagesdosis_ml
        settings.setdefault("pool_flockung", {})["start_hour"] = self.pool_flockung_start_hour
        settings.setdefault("pool_flockung", {})["ml_pro_l_frischwasser"] = self.pool_flockung_ml_pro_l_frischwasser
        settings.setdefault("pool_flockung", {})["nachdosierung_min_l"] = self.pool_flockung_nachdosierung_min_l
        settings.setdefault("pool_flockung", {})["pumpe_ml_min"] = self.pool_flockung_pumpe_ml_min
        settings.setdefault("pool_flockung", {})["kanister_ml"] = self.pool_flockung_kanister_ml
        settings.setdefault("pool_flockung", {})["warnung_ml"] = self.pool_flockung_warnung_ml
        settings.setdefault("pool_flockung", {})["kritisch_ml"] = self.pool_flockung_kritisch_ml
        return settings

    def snapshot(self) -> dict[str, float | int | str]:
        return {
            "mischer_reserve_k": self.mischer_reserve_k,
            "wp_parallel_ab_aktive_kreise": self.wp_parallel_ab_aktive_kreise,
            "brauchwasser_soll_c": self.brauchwasser_soll_c,
            "brauchwasser_hysterese_k": self.brauchwasser_hysterese_k,
            "brauchwasser_kessel_reserve_k": self.brauchwasser_kessel_reserve_k,
            "pool_zieltemperatur_c": self.pool_zieltemperatur_c,
            "pool_heizung_hysterese_k": self.pool_heizung_hysterese_k,
            "pool_speicher_modus": self.pool_speicher_modus,
            "pool_speicher_max_c": self.pool_speicher_max_c,
            "pool_speicher_verstaerkung": self.pool_speicher_verstaerkung,
            "pool_heizung_vl_min_c": self.pool_heizung_vl_min_c,
            "pool_heizung_vl_max_c": self.pool_heizung_vl_max_c,
            "pool_heizung_vl_basis_delta_k": self.pool_heizung_vl_basis_delta_k,
            "pool_heizung_vl_verstaerkung": self.pool_heizung_vl_verstaerkung,
            "brunnen_min_druck_bar": self.brunnen_min_druck_bar,
            "brunnen_max_druck_bar": self.brunnen_max_druck_bar,
            "brunnen_regeldruck_bar": self.brunnen_regeldruck_bar,
            "brunnen_fu_start_pct": self.brunnen_fu_start_pct,
            "brunnen_fu_max_pct": self.brunnen_fu_max_pct,
            "brunnen_kp_pct_pro_bar": self.brunnen_kp_pct_pro_bar,
            "brunnen_fu_ramp_up_pct_s": self.brunnen_fu_ramp_up_pct_s,
            "brunnen_fu_ramp_down_pct_s": self.brunnen_fu_ramp_down_pct_s,
            "brunnen_fu_stop_ramp_down_pct_s": self.brunnen_fu_stop_ramp_down_pct_s,
            "brunnen_flow_min_l_min": self.brunnen_flow_min_l_min,
            "brunnen_flow_timeout_s": self.brunnen_flow_timeout_s,
            "brunnen_flow_stop_tolerance_bar": self.brunnen_flow_stop_tolerance_bar,
            "pool_nachspeisung_testmodus": self.pool_nachspeisung_testmodus,
            "pool_nachspeisung_start_hour": self.pool_nachspeisung_start_hour,
            "pool_nachspeisung_end_hour": self.pool_nachspeisung_end_hour,
            "pool_nachspeisung_delay_s": self.pool_nachspeisung_delay_s,
            "pool_nachspeisung_close_delay_s": self.pool_nachspeisung_close_delay_s,
            "pool_nachspeisung_meter_settle_s": self.pool_nachspeisung_meter_settle_s,
            "pool_nachspeisung_max_fill_s": self.pool_nachspeisung_max_fill_s,
            "pool_flockung_tagesdosis_ml": self.pool_flockung_tagesdosis_ml,
            "pool_flockung_start_hour": self.pool_flockung_start_hour,
            "pool_flockung_ml_pro_l_frischwasser": self.pool_flockung_ml_pro_l_frischwasser,
            "pool_flockung_nachdosierung_min_l": self.pool_flockung_nachdosierung_min_l,
            "pool_flockung_pumpe_ml_min": self.pool_flockung_pumpe_ml_min,
            "pool_flockung_kanister_ml": self.pool_flockung_kanister_ml,
            "pool_flockung_warnung_ml": self.pool_flockung_warnung_ml,
            "pool_flockung_kritisch_ml": self.pool_flockung_kritisch_ml,
        }

    def save(self) -> None:
        if self.store is not None:
            self.store.save(self.snapshot())

    def _apply_saved(self, raw: dict[str, Any]) -> None:
        if not isinstance(raw, dict):
            return
        for name, value in raw.items():
            try:
                if name == "mischer_reserve_k":
                    self.mischer_reserve_k = max(0.0, min(15.0, float(str(value).replace(",", "."))))
                elif name == "wp_parallel_ab_aktive_kreise":
                    self.wp_parallel_ab_aktive_kreise = max(1, min(10, int(float(str(value).replace(",", ".")))))
                elif name == "brauchwasser_soll_c":
                    self.brauchwasser_soll_c = max(30.0, min(70.0, float(str(value).replace(",", "."))))
                elif name == "brauchwasser_hysterese_k":
                    self.brauchwasser_hysterese_k = max(1.0, min(20.0, float(str(value).replace(",", "."))))
                elif name == "brauchwasser_kessel_reserve_k":
                    self.brauchwasser_kessel_reserve_k = max(0.0, min(30.0, float(str(value).replace(",", "."))))
                elif name in {
                    "pool_zieltemperatur_c",
                    "pool_speicher_modus",
                    "pool_speicher_max_c",
                    "pool_speicher_verstaerkung",
                    "pool_heizung_hysterese_k",
                    "pool_heizung_vl_min_c",
                    "pool_heizung_vl_max_c",
                    "pool_heizung_vl_basis_delta_k",
                    "pool_heizung_vl_verstaerkung",
                }:
                    self.set(name, value)
                elif name == "brunnen_min_druck_bar":
                    self.set(name, value)
                elif name == "brunnen_max_druck_bar":
                    self.set(name, value)
                elif name == "brunnen_regeldruck_bar":
                    self.set(name, value)
                elif name in {
                    "brunnen_fu_start_pct",
                    "brunnen_fu_max_pct",
                    "brunnen_kp_pct_pro_bar",
                    "brunnen_fu_ramp_up_pct_s",
                    "brunnen_fu_ramp_down_pct_s",
                    "brunnen_fu_stop_ramp_down_pct_s",
                    "brunnen_flow_min_l_min",
                    "brunnen_flow_timeout_s",
                    "brunnen_flow_stop_tolerance_bar",
                    "pool_nachspeisung_testmodus",
                    "pool_nachspeisung_start_hour",
                    "pool_nachspeisung_end_hour",
                    "pool_nachspeisung_delay_s",
                    "pool_nachspeisung_close_delay_s",
                    "pool_nachspeisung_meter_settle_s",
                    "pool_nachspeisung_max_fill_s",
                    "pool_flockung_tagesdosis_ml",
                    "pool_flockung_start_hour",
                    "pool_flockung_ml_pro_l_frischwasser",
                    "pool_flockung_nachdosierung_min_l",
                    "pool_flockung_pumpe_ml_min",
                    "pool_flockung_kanister_ml",
                    "pool_flockung_warnung_ml",
                    "pool_flockung_kritisch_ml",
                }:
                    self.set(name, value)
            except (TypeError, ValueError):
                continue


def _setting(settings: dict[str, Any], path: str, default: Any) -> Any:
    node: Any = settings
    for part in path.split("."):
        if not isinstance(node, dict) or part not in node:
            return default
        node = node[part]
    return node


def _as_bool(value: Any) -> bool:
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "on", "yes", "ja", "ein"}
    return bool(value)
