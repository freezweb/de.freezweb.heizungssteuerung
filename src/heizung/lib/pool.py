"""Pool-Nachspeisung und Flockungsmittel-Dosierung."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime, timedelta
from typing import Any

from .state import StateStore


@dataclass(frozen=True)
class PoolProdinoConfig:
    enabled: bool = False
    protocol: str = "modbus_tcp"
    host: str = "10.1.1.146"
    port: int = 502
    unit_id: int = 1
    timeout_s: float = 0.5
    poll_interval_s: float = 1.0
    topic_base: str = "heizung/prodino_pool"
    input_index: int = 1
    float_empty_high: bool = True
    valve_component: str = "pool_nachfuellventil"
    pump_component: str = "pool_flockung_pumpe"
    float_component: str = "pool_schwimmer_zu_leer"
    state_persist_path: str = "state/pool_nachspeisung.json"
    health_timeout_s: float = 90.0

    @classmethod
    def from_settings(cls, settings: dict[str, Any], mqtt_base: str = "heizung") -> "PoolProdinoConfig":
        raw = settings.get("pool_prodino", {})
        if not isinstance(raw, dict):
            raw = {}
        return cls(
            enabled=bool(raw.get("enabled", False)),
            protocol=str(raw.get("protocol", "modbus_tcp")).lower(),
            host=str(raw.get("host", "10.1.1.146")),
            port=int(raw.get("port", 502)),
            unit_id=int(raw.get("unit_id", 1)),
            timeout_s=max(0.1, float(raw.get("timeout_s", 0.5))),
            poll_interval_s=max(0.2, float(raw.get("poll_interval_s", 1.0))),
            topic_base=str(raw.get("topic_base", f"{mqtt_base.strip('/')}/prodino_pool")).strip("/"),
            input_index=max(1, int(raw.get("input_index", 1))),
            float_empty_high=bool(raw.get("float_empty_high", True)),
            valve_component=str(raw.get("valve_component", "pool_nachfuellventil")),
            pump_component=str(raw.get("pump_component", "pool_flockung_pumpe")),
            float_component=str(raw.get("float_component", raw.get("legacy_float_component", "pool_schwimmer_zu_leer"))),
            state_persist_path=str(raw.get("state_persist_path", "state/pool_nachspeisung.json")),
            health_timeout_s=max(1.0, float(raw.get("health_timeout_s", 90.0))),
        )


@dataclass
class PoolRuntimeState:
    pending_since_ts: float | None = None
    filling_since_ts: float | None = None
    full_since_ts: float | None = None
    fill_start_meter_l: float | None = None
    dosed_fill_liters: float = 0.0
    integrated_fill_liters: float = 0.0
    last_flow_integrated_ts: float | None = None
    pending_meter_since_ts: float | None = None
    pending_meter_start_l: float | None = None
    pending_meter_fill_seconds: float = 0.0
    filling_external: bool = False
    dosing_until_ts: float | None = None
    last_fill_attempt_day: str = ""
    max_fill_blocked_day: str = ""
    last_daily_dose_day: str = ""
    last_fill_liters: float = 0.0
    last_fill_seconds: float = 0.0
    last_dose_ts: float | None = None
    last_dose_ml: float = 0.0
    last_dose_seconds: float = 0.0
    last_dose_reason: str = ""
    canister_capacity_ml: float = 5000.0
    canister_remaining_ml: float = 5000.0
    canister_used_ml: float = 0.0
    canister_last_reset_ts: float | None = None
    daily_usage_ml: dict[str, float] = field(default_factory=dict)

    @classmethod
    def from_store(cls, store: StateStore | None) -> "PoolRuntimeState":
        if store is None:
            return cls()
        raw = store.load()
        if not isinstance(raw, dict):
            return cls()
        return cls(
            pending_since_ts=_optional_float(raw.get("pending_since_ts")),
            filling_since_ts=_optional_float(raw.get("filling_since_ts")),
            full_since_ts=_optional_float(raw.get("full_since_ts")),
            fill_start_meter_l=_optional_float(raw.get("fill_start_meter_l")),
            dosed_fill_liters=float(raw.get("dosed_fill_liters", 0.0) or 0.0),
            integrated_fill_liters=float(raw.get("integrated_fill_liters", 0.0) or 0.0),
            last_flow_integrated_ts=_optional_float(raw.get("last_flow_integrated_ts")),
            pending_meter_since_ts=_optional_float(raw.get("pending_meter_since_ts")),
            pending_meter_start_l=_optional_float(raw.get("pending_meter_start_l")),
            pending_meter_fill_seconds=float(raw.get("pending_meter_fill_seconds", 0.0) or 0.0),
            filling_external=bool(raw.get("filling_external", False)),
            dosing_until_ts=_optional_float(raw.get("dosing_until_ts")),
            last_fill_attempt_day=str(raw.get("last_fill_attempt_day", "")),
            max_fill_blocked_day=str(raw.get("max_fill_blocked_day", "")),
            last_daily_dose_day=str(raw.get("last_daily_dose_day", "")),
            last_fill_liters=float(raw.get("last_fill_liters", 0.0) or 0.0),
            last_fill_seconds=float(raw.get("last_fill_seconds", 0.0) or 0.0),
            last_dose_ts=_optional_float(raw.get("last_dose_ts")),
            last_dose_ml=float(raw.get("last_dose_ml", 0.0) or 0.0),
            last_dose_seconds=float(raw.get("last_dose_seconds", 0.0) or 0.0),
            last_dose_reason=str(raw.get("last_dose_reason", "")),
            canister_capacity_ml=float(raw.get("canister_capacity_ml", 5000.0) or 5000.0),
            canister_remaining_ml=float(raw.get("canister_remaining_ml", raw.get("canister_capacity_ml", 5000.0)) or 0.0),
            canister_used_ml=float(raw.get("canister_used_ml", 0.0) or 0.0),
            canister_last_reset_ts=_optional_float(raw.get("canister_last_reset_ts")),
            daily_usage_ml=_float_mapping(raw.get("daily_usage_ml")),
        )

    def as_payload(self) -> dict[str, Any]:
        return {
            "pending_since_ts": self.pending_since_ts,
            "filling_since_ts": self.filling_since_ts,
            "full_since_ts": self.full_since_ts,
            "fill_start_meter_l": self.fill_start_meter_l,
            "dosed_fill_liters": round(self.dosed_fill_liters, 2),
            "integrated_fill_liters": round(self.integrated_fill_liters, 2),
            "last_flow_integrated_ts": self.last_flow_integrated_ts,
            "pending_meter_since_ts": self.pending_meter_since_ts,
            "pending_meter_start_l": self.pending_meter_start_l,
            "pending_meter_fill_seconds": round(self.pending_meter_fill_seconds, 1),
            "filling_external": self.filling_external,
            "dosing_until_ts": self.dosing_until_ts,
            "last_fill_attempt_day": self.last_fill_attempt_day,
            "max_fill_blocked_day": self.max_fill_blocked_day,
            "last_daily_dose_day": self.last_daily_dose_day,
            "last_fill_liters": round(self.last_fill_liters, 2),
            "last_fill_seconds": round(self.last_fill_seconds, 1),
            "last_dose_ts": self.last_dose_ts,
            "last_dose_ml": round(self.last_dose_ml, 2),
            "last_dose_seconds": round(self.last_dose_seconds, 1),
            "last_dose_reason": self.last_dose_reason,
            "canister_capacity_ml": round(self.canister_capacity_ml, 2),
            "canister_remaining_ml": round(self.canister_remaining_ml, 2),
            "canister_used_ml": round(self.canister_used_ml, 2),
            "canister_last_reset_ts": self.canister_last_reset_ts,
            "daily_usage_ml": {day: round(value, 2) for day, value in sorted(self.daily_usage_ml.items())},
        }


@dataclass(frozen=True)
class PoolControlState:
    enabled: bool
    float_empty: bool | None
    float_full: bool | None
    valve_open: bool
    dosing_pump_on: bool
    pending: bool
    filling: bool
    reason: str
    fill_elapsed_s: float
    current_fill_liters: float
    dosing_remaining_s: float
    last_fill_liters: float
    last_dose_ts: float | None
    last_dose_ml: float
    last_dose_seconds: float
    last_dose_reason: str
    canister_capacity_ml: float
    canister_remaining_ml: float
    canister_used_ml: float
    canister_remaining_pct: float
    canister_low: bool
    canister_critical: bool
    canister_reorder_needed: bool
    canister_last_reset_ts: float | None
    flockung_usage_today_ml: float
    flockung_avg_daily_ml: float
    flockung_days_remaining: float | None
    flockung_expected_empty_ts: float | None

    def as_payload(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "float_empty": self.float_empty,
            "float_full": self.float_full,
            "valve_open": self.valve_open,
            "dosing_pump_on": self.dosing_pump_on,
            "pending": self.pending,
            "filling": self.filling,
            "reason": self.reason,
            "fill_elapsed_s": round(self.fill_elapsed_s, 1),
            "current_fill_liters": round(self.current_fill_liters, 2),
            "dosing_remaining_s": round(self.dosing_remaining_s, 1),
            "last_fill_liters": round(self.last_fill_liters, 2),
            "last_dose_ts": self.last_dose_ts,
            "last_dose_ml": round(self.last_dose_ml, 2),
            "last_dose_seconds": round(self.last_dose_seconds, 1),
            "last_dose_reason": self.last_dose_reason,
            "canister_capacity_ml": round(self.canister_capacity_ml, 2),
            "canister_remaining_ml": round(self.canister_remaining_ml, 2),
            "canister_used_ml": round(self.canister_used_ml, 2),
            "canister_remaining_pct": round(self.canister_remaining_pct, 1),
            "canister_low": self.canister_low,
            "canister_critical": self.canister_critical,
            "canister_reorder_needed": self.canister_reorder_needed,
            "canister_last_reset_ts": self.canister_last_reset_ts,
            "flockung_usage_today_ml": round(self.flockung_usage_today_ml, 2),
            "flockung_avg_daily_ml": round(self.flockung_avg_daily_ml, 2),
            "flockung_days_remaining": (
                None if self.flockung_days_remaining is None else round(self.flockung_days_remaining, 1)
            ),
            "flockung_expected_empty_ts": self.flockung_expected_empty_ts,
        }


class PoolController:
    def __init__(self, config: PoolProdinoConfig, store: StateStore | None = None) -> None:
        self.config = config
        self.store = store
        self.runtime = PoolRuntimeState.from_store(store)
        self.state = PoolControlState(
            enabled=False,
            float_empty=None,
            float_full=None,
            valve_open=False,
            dosing_pump_on=False,
            pending=False,
            filling=False,
            reason="init",
            fill_elapsed_s=0.0,
            current_fill_liters=0.0,
            dosing_remaining_s=0.0,
            last_fill_liters=0.0,
            last_dose_ts=None,
            last_dose_ml=0.0,
            last_dose_seconds=0.0,
            last_dose_reason="",
            canister_capacity_ml=5000.0,
            canister_remaining_ml=5000.0,
            canister_used_ml=0.0,
            canister_remaining_pct=100.0,
            canister_low=False,
            canister_critical=False,
            canister_reorder_needed=False,
            canister_last_reset_ts=None,
            flockung_usage_today_ml=0.0,
            flockung_avg_daily_ml=0.0,
            flockung_days_remaining=None,
            flockung_expected_empty_ts=None,
        )

    def compute(
        self,
        *,
        now_ts: float,
        float_empty: bool | None,
        test_mode: bool,
        fill_delay_s: float,
        start_hour: int,
        end_hour: int,
        close_delay_s: float,
        meter_settle_s: float,
        max_fill_s: float,
        daily_dose_ml: float,
        daily_dose_hour: int,
        fresh_ml_per_l: float,
        pump_ml_min: float,
        canister_capacity_ml: float = 5000.0,
        canister_warn_ml: float = 750.0,
        canister_critical_ml: float = 250.0,
        fresh_dose_min_l: float = 50.0,
        water_meter_total_l: float | None = None,
        water_flow_l_min: float | None = None,
        valve_actual_open: bool | None = None,
    ) -> PoolControlState:
        self._update_canister_limits(canister_capacity_ml)
        if not self.config.enabled:
            self._reset_fill()
            self.state = self._state(
                False,
                float_empty,
                False,
                "deaktiviert",
                now_ts,
                canister_warn_ml=canister_warn_ml,
                canister_critical_ml=canister_critical_ml,
                water_meter_total_l=water_meter_total_l,
            )
            self._save()
            return self.state

        now_dt = datetime.fromtimestamp(now_ts)
        today = now_dt.date().isoformat()
        fill_delay_s = max(0.0, float(fill_delay_s))
        close_delay_s = max(0.0, float(close_delay_s))
        meter_settle_s = max(0.0, float(meter_settle_s))
        max_fill_s = max(1.0, float(max_fill_s))
        pump_ml_min = max(0.1, float(pump_ml_min))
        actual_fill_active = bool(valve_actual_open)

        waiting_for_meter = self._complete_pending_meter_dose(
            now_ts,
            fresh_ml_per_l,
            pump_ml_min,
            water_meter_total_l,
            meter_settle_s,
        )
        reason = "warte_wasserzaehler" if waiting_for_meter else "bereit"
        valve_open = False
        actual_fill_handled = False
        if float_empty is None:
            reason = "schwimmer_unbekannt"
            if not actual_fill_active:
                self._reset_fill()
        elif not float_empty:
            if self.runtime.filling_since_ts is not None and self.runtime.filling_external and actual_fill_active:
                reason = "fuellt_istventil"
                self.runtime.full_since_ts = None
                self._continue_fill(
                    now_ts,
                    water_flow_l_min,
                    fresh_ml_per_l,
                    pump_ml_min,
                    water_meter_total_l,
                    fresh_dose_min_l,
                )
                actual_fill_handled = True
            elif self.runtime.filling_since_ts is not None and self.runtime.filling_external:
                reason = "pool_voll"
                if self._finish_fill(now_ts, fresh_ml_per_l, pump_ml_min, water_meter_total_l, meter_settle_s):
                    reason = "warte_wasserzaehler"
            elif self.runtime.filling_since_ts is not None:
                if self.runtime.full_since_ts is None:
                    self.runtime.full_since_ts = now_ts
                if now_ts - self.runtime.full_since_ts >= close_delay_s:
                    reason = "pool_voll"
                    if self._finish_fill(now_ts, fresh_ml_per_l, pump_ml_min, water_meter_total_l, meter_settle_s):
                        reason = "warte_wasserzaehler"
                else:
                    reason = "schliessverzoegerung"
                    valve_open = True
            else:
                reason = "warte_wasserzaehler" if waiting_for_meter else "pool_voll"
                self._reset_fill()
        else:
            self.runtime.full_since_ts = None
            filling_already_active = self.runtime.filling_since_ts is not None and not self.runtime.filling_external
            allowed_to_start = bool(test_mode) or _hour_in_window(now_dt.hour, start_hour, end_hour)
            if self.runtime.filling_since_ts is not None and self.runtime.filling_external:
                if actual_fill_active:
                    reason = "fuellt_istventil"
                    self._continue_fill(
                        now_ts,
                        water_flow_l_min,
                        fresh_ml_per_l,
                        pump_ml_min,
                        water_meter_total_l,
                        fresh_dose_min_l,
                    )
                    actual_fill_handled = True
                else:
                    reason = "pool_voll"
                    if self._finish_fill(now_ts, fresh_ml_per_l, pump_ml_min, water_meter_total_l, meter_settle_s):
                        reason = "warte_wasserzaehler"
            elif not allowed_to_start and not filling_already_active:
                reason = "wartet_bis_startzeit"
                self.runtime.pending_since_ts = None
            elif not test_mode and self.runtime.max_fill_blocked_day == today and not filling_already_active:
                reason = "max_fuellzeit_heute_erreicht"
                self.runtime.pending_since_ts = None
            else:
                if self.runtime.filling_since_ts is None:
                    if self.runtime.pending_since_ts is None:
                        self.runtime.pending_since_ts = now_ts
                    elapsed_pending = now_ts - self.runtime.pending_since_ts
                    if elapsed_pending < fill_delay_s:
                        reason = "verzoegerung"
                    else:
                        self._start_fill(now_ts, water_meter_total_l, external=False)
                if self.runtime.filling_since_ts is not None:
                    fill_elapsed_s = now_ts - self.runtime.filling_since_ts
                    if fill_elapsed_s <= max_fill_s:
                        valve_open = True
                        reason = "fuellt"
                        self._continue_fill(
                            now_ts,
                            water_flow_l_min,
                            fresh_ml_per_l,
                            pump_ml_min,
                            water_meter_total_l,
                            fresh_dose_min_l,
                        )
                    else:
                        reason = "max_fuellzeit_erreicht"
                        if not test_mode:
                            self.runtime.max_fill_blocked_day = today
                        if self._finish_fill(now_ts, fresh_ml_per_l, pump_ml_min, water_meter_total_l, meter_settle_s):
                            reason = "warte_wasserzaehler"

        if actual_fill_active and not valve_open and self.runtime.filling_since_ts is None:
            self._start_fill(now_ts, water_meter_total_l, external=True)
            reason = "fuellt_istventil"
        if (
            actual_fill_active
            and not actual_fill_handled
            and not valve_open
            and self.runtime.filling_since_ts is not None
        ):
            self.runtime.filling_external = True
            self.runtime.full_since_ts = None
            reason = "fuellt_istventil"
            self._continue_fill(
                now_ts,
                water_flow_l_min,
                fresh_ml_per_l,
                pump_ml_min,
                water_meter_total_l,
                fresh_dose_min_l,
            )

        self._schedule_daily_dose(today, now_dt.hour, daily_dose_hour, daily_dose_ml, pump_ml_min, now_ts)
        dosing_on = bool(self.runtime.dosing_until_ts is not None and now_ts < self.runtime.dosing_until_ts)
        if self.runtime.dosing_until_ts is not None and now_ts >= self.runtime.dosing_until_ts:
            self.runtime.dosing_until_ts = None
            dosing_on = False

        self.state = self._state(
            True,
            float_empty,
            valve_open,
            reason,
            now_ts,
            dosing_on,
            canister_warn_ml=canister_warn_ml,
            canister_critical_ml=canister_critical_ml,
            water_meter_total_l=water_meter_total_l,
            fill_active=valve_open or actual_fill_active,
        )
        self._save()
        return self.state

    def reset_flockung_canister(self, now_ts: float, capacity_ml: float = 5000.0) -> PoolControlState:
        capacity_ml = max(1.0, float(capacity_ml))
        self.runtime.canister_capacity_ml = capacity_ml
        self.runtime.canister_remaining_ml = capacity_ml
        self.runtime.canister_used_ml = 0.0
        self.runtime.canister_last_reset_ts = now_ts
        self.runtime.daily_usage_ml = {}
        self.state = self._state(
            self.state.enabled,
            self.state.float_empty,
            self.state.valve_open,
            "flockung_kanister_reset",
            now_ts,
            self.state.dosing_pump_on,
        )
        self._save()
        return self.state

    def add_manual_flockung_dose(
        self,
        now_ts: float,
        dose_ml: float,
        pump_ml_min: float,
        *,
        reason: str = "manuell",
    ) -> PoolControlState:
        dose_ml = max(0.0, float(dose_ml))
        pump_ml_min = max(0.1, float(pump_ml_min))
        self._add_dose_seconds(
            dose_ml / pump_ml_min * 60.0,
            now_ts,
            dose_ml=dose_ml,
            reason=reason,
        )
        self.state = self._state(
            self.state.enabled,
            self.state.float_empty,
            self.state.valve_open,
            reason,
            now_ts,
            True,
        )
        self._save()
        return self.state

    def _finish_fill(
        self,
        now_ts: float,
        fresh_ml_per_l: float,
        pump_ml_min: float,
        water_meter_total_l: float | None = None,
        meter_settle_s: float = 0.0,
    ) -> bool:
        if self.runtime.filling_since_ts is not None:
            duration_s = max(0.0, now_ts - self.runtime.filling_since_ts)
            meter_total_l = _optional_float(water_meter_total_l)
            if (
                meter_total_l is not None
                and self.runtime.fill_start_meter_l is not None
                and meter_total_l > self.runtime.fill_start_meter_l
            ):
                liters = max(
                    meter_total_l - self.runtime.fill_start_meter_l,
                    self.runtime.integrated_fill_liters,
                )
                self._record_fill_and_dose(
                    liters,
                    duration_s,
                    fresh_ml_per_l,
                    pump_ml_min,
                    now_ts,
                    already_dosed_liters=self.runtime.dosed_fill_liters,
                )
            elif self.runtime.integrated_fill_liters > 0.0:
                self._record_fill_and_dose(
                    self.runtime.integrated_fill_liters,
                    duration_s,
                    fresh_ml_per_l,
                    pump_ml_min,
                    now_ts,
                    already_dosed_liters=self.runtime.dosed_fill_liters,
                )
            elif self.runtime.fill_start_meter_l is not None and meter_settle_s > 0:
                self.runtime.pending_meter_since_ts = now_ts
                self.runtime.pending_meter_start_l = self.runtime.fill_start_meter_l
                self.runtime.pending_meter_fill_seconds = duration_s
                self._reset_fill()
                return True
            else:
                self._record_fill_and_dose(0.0, duration_s, fresh_ml_per_l, pump_ml_min, now_ts)
        self._reset_fill()
        return False

    def _complete_pending_meter_dose(
        self,
        now_ts: float,
        fresh_ml_per_l: float,
        pump_ml_min: float,
        water_meter_total_l: float | None,
        meter_settle_s: float,
    ) -> bool:
        if self.runtime.pending_meter_since_ts is None:
            return False
        meter_total_l = _optional_float(water_meter_total_l)
        start_l = self.runtime.pending_meter_start_l
        if meter_total_l is not None and start_l is not None and meter_total_l > start_l:
            self._record_fill_and_dose(
                meter_total_l - start_l,
                self.runtime.pending_meter_fill_seconds,
                fresh_ml_per_l,
                pump_ml_min,
                now_ts,
            )
            self._reset_pending_meter()
            return False
        if now_ts - self.runtime.pending_meter_since_ts >= meter_settle_s:
            self._record_fill_and_dose(
                0.0,
                self.runtime.pending_meter_fill_seconds,
                fresh_ml_per_l,
                pump_ml_min,
                now_ts,
            )
            self._reset_pending_meter()
            return False
        return True

    def _record_fill_and_dose(
        self,
        liters: float,
        duration_s: float,
        fresh_ml_per_l: float,
        pump_ml_min: float,
        now_ts: float,
        *,
        already_dosed_liters: float = 0.0,
    ) -> None:
        liters = max(0.0, float(liters))
        self.runtime.last_fill_seconds = max(0.0, float(duration_s))
        self.runtime.last_fill_liters = liters
        remaining_liters = max(0.0, liters - max(0.0, float(already_dosed_liters)))
        dose_ml = remaining_liters * max(0.0, fresh_ml_per_l)
        self._add_dose_seconds(
            dose_ml / max(0.1, pump_ml_min) * 60.0,
            now_ts,
            dose_ml=dose_ml,
            reason="brunnenwasser",
        )

    def _dose_running_fill_delta(
        self,
        now_ts: float,
        fresh_ml_per_l: float,
        pump_ml_min: float,
        water_meter_total_l: float | None,
        fresh_dose_min_l: float,
    ) -> None:
        if fresh_ml_per_l <= 0.0:
            return
        current_liters = self._current_fill_liters(water_meter_total_l)
        delta_liters = current_liters - max(0.0, self.runtime.dosed_fill_liters)
        if delta_liters < max(1.0, float(fresh_dose_min_l)):
            return
        dose_ml = delta_liters * max(0.0, fresh_ml_per_l)
        self._add_dose_seconds(
            dose_ml / max(0.1, pump_ml_min) * 60.0,
            now_ts,
            dose_ml=dose_ml,
            reason="brunnenwasser_laufend",
        )
        self.runtime.dosed_fill_liters += delta_liters

    def _integrate_running_fill(self, now_ts: float, water_flow_l_min: float | None) -> None:
        flow_l_min = _optional_float(water_flow_l_min)
        if flow_l_min is None:
            self.runtime.last_flow_integrated_ts = now_ts
            return
        if self.runtime.last_flow_integrated_ts is None:
            self.runtime.last_flow_integrated_ts = now_ts
            return
        dt_s = max(0.0, now_ts - self.runtime.last_flow_integrated_ts)
        self.runtime.last_flow_integrated_ts = now_ts
        if flow_l_min <= 0.0 or dt_s <= 0.0:
            return
        self.runtime.integrated_fill_liters += flow_l_min * dt_s / 60.0

    def _start_fill(self, now_ts: float, water_meter_total_l: float | None, *, external: bool) -> None:
        self.runtime.filling_since_ts = now_ts
        self.runtime.fill_start_meter_l = _optional_float(water_meter_total_l)
        self.runtime.dosed_fill_liters = 0.0
        self.runtime.integrated_fill_liters = 0.0
        self.runtime.last_flow_integrated_ts = now_ts
        self.runtime.filling_external = external

    def _continue_fill(
        self,
        now_ts: float,
        water_flow_l_min: float | None,
        fresh_ml_per_l: float,
        pump_ml_min: float,
        water_meter_total_l: float | None,
        fresh_dose_min_l: float,
    ) -> None:
        self._integrate_running_fill(now_ts, water_flow_l_min)
        self._dose_running_fill_delta(
            now_ts,
            fresh_ml_per_l,
            pump_ml_min,
            water_meter_total_l,
            fresh_dose_min_l,
        )

    def _current_fill_liters(self, water_meter_total_l: float | None) -> float:
        meter_total_l = _optional_float(water_meter_total_l)
        meter_delta_l = 0.0
        if (
            self.runtime.filling_since_ts is not None
            and self.runtime.fill_start_meter_l is not None
            and meter_total_l is not None
        ):
            meter_delta_l = max(0.0, meter_total_l - self.runtime.fill_start_meter_l)
        return max(meter_delta_l, self.runtime.integrated_fill_liters)

    def _reset_fill(self) -> None:
        self.runtime.pending_since_ts = None
        self.runtime.filling_since_ts = None
        self.runtime.full_since_ts = None
        self.runtime.fill_start_meter_l = None
        self.runtime.dosed_fill_liters = 0.0
        self.runtime.integrated_fill_liters = 0.0
        self.runtime.last_flow_integrated_ts = None
        self.runtime.filling_external = False

    def _reset_pending_meter(self) -> None:
        self.runtime.pending_meter_since_ts = None
        self.runtime.pending_meter_start_l = None
        self.runtime.pending_meter_fill_seconds = 0.0

    def _schedule_daily_dose(
        self,
        today: str,
        current_hour: int,
        dose_hour: int,
        dose_ml: float,
        pump_ml_min: float,
        now_ts: float,
    ) -> None:
        if dose_ml <= 0 or current_hour != max(0, min(23, int(dose_hour))):
            return
        if self.runtime.last_daily_dose_day == today:
            return
        self.runtime.last_daily_dose_day = today
        self._add_dose_seconds(
            float(dose_ml) / max(0.1, float(pump_ml_min)) * 60.0,
            now_ts,
            dose_ml=float(dose_ml),
            reason="tagesdosis",
        )

    def _add_dose_seconds(self, seconds: float, now_ts: float, *, dose_ml: float, reason: str) -> None:
        if seconds <= 0:
            return
        dose_ml = max(0.0, float(dose_ml))
        base = max(now_ts, self.runtime.dosing_until_ts or now_ts)
        self.runtime.dosing_until_ts = base + seconds
        self.runtime.last_dose_ts = now_ts
        self.runtime.last_dose_ml = dose_ml
        self.runtime.last_dose_seconds = seconds
        self.runtime.last_dose_reason = reason
        self.runtime.canister_remaining_ml = max(0.0, self.runtime.canister_remaining_ml - dose_ml)
        self.runtime.canister_used_ml = max(0.0, self.runtime.canister_used_ml + dose_ml)
        self._record_daily_usage(now_ts, dose_ml)

    def _state(
        self,
        enabled: bool,
        float_empty: bool | None,
        valve_open: bool,
        reason: str,
        now_ts: float,
        dosing_on: bool | None = None,
        canister_warn_ml: float = 750.0,
        canister_critical_ml: float = 250.0,
        water_meter_total_l: float | None = None,
        fill_active: bool | None = None,
    ) -> PoolControlState:
        fill_elapsed_s = 0.0
        if self.runtime.filling_since_ts is not None:
            fill_elapsed_s = max(0.0, now_ts - self.runtime.filling_since_ts)
        current_fill_liters = self._current_fill_liters(water_meter_total_l)
        dosing_remaining_s = 0.0
        if self.runtime.dosing_until_ts is not None:
            dosing_remaining_s = max(0.0, self.runtime.dosing_until_ts - now_ts)
        float_full = None if float_empty is None else not float_empty
        canister_capacity_ml = max(1.0, self.runtime.canister_capacity_ml)
        canister_remaining_ml = max(0.0, min(canister_capacity_ml, self.runtime.canister_remaining_ml))
        canister_remaining_pct = canister_remaining_ml / canister_capacity_ml * 100.0
        critical_ml = max(0.0, float(canister_critical_ml))
        warn_ml = max(critical_ml, float(canister_warn_ml))
        canister_critical = canister_remaining_ml <= critical_ml
        canister_low = canister_remaining_ml <= warn_ml
        usage_today_ml = self._usage_today_ml(now_ts)
        avg_daily_ml = self._average_daily_usage_ml(now_ts)
        days_remaining = canister_remaining_ml / avg_daily_ml if avg_daily_ml > 0 else None
        expected_empty_ts = now_ts + days_remaining * 86400.0 if days_remaining is not None else None
        return PoolControlState(
            enabled=enabled,
            float_empty=float_empty,
            float_full=float_full,
            valve_open=valve_open,
            dosing_pump_on=bool(dosing_on) if dosing_on is not None else dosing_remaining_s > 0,
            pending=self.runtime.pending_since_ts is not None and self.runtime.filling_since_ts is None,
            filling=self.runtime.filling_since_ts is not None and (valve_open if fill_active is None else fill_active),
            reason=reason,
            fill_elapsed_s=fill_elapsed_s,
            current_fill_liters=current_fill_liters,
            dosing_remaining_s=dosing_remaining_s,
            last_fill_liters=self.runtime.last_fill_liters,
            last_dose_ts=self.runtime.last_dose_ts,
            last_dose_ml=self.runtime.last_dose_ml,
            last_dose_seconds=self.runtime.last_dose_seconds,
            last_dose_reason=self.runtime.last_dose_reason,
            canister_capacity_ml=canister_capacity_ml,
            canister_remaining_ml=canister_remaining_ml,
            canister_used_ml=max(0.0, self.runtime.canister_used_ml),
            canister_remaining_pct=canister_remaining_pct,
            canister_low=canister_low,
            canister_critical=canister_critical,
            canister_reorder_needed=canister_low,
            canister_last_reset_ts=self.runtime.canister_last_reset_ts,
            flockung_usage_today_ml=usage_today_ml,
            flockung_avg_daily_ml=avg_daily_ml,
            flockung_days_remaining=days_remaining,
            flockung_expected_empty_ts=expected_empty_ts,
        )

    def _update_canister_limits(self, capacity_ml: float) -> None:
        capacity_ml = max(1.0, float(capacity_ml))
        old_capacity = max(1.0, float(self.runtime.canister_capacity_ml or capacity_ml))
        if self.runtime.canister_remaining_ml < 0:
            self.runtime.canister_remaining_ml = 0.0
        if abs(old_capacity - capacity_ml) > 0.001:
            self.runtime.canister_capacity_ml = capacity_ml
            self.runtime.canister_remaining_ml = min(capacity_ml, self.runtime.canister_remaining_ml)
        else:
            self.runtime.canister_capacity_ml = capacity_ml

    def _record_daily_usage(self, now_ts: float, dose_ml: float) -> None:
        day = datetime.fromtimestamp(now_ts).date().isoformat()
        self.runtime.daily_usage_ml[day] = max(0.0, self.runtime.daily_usage_ml.get(day, 0.0) + dose_ml)
        self._trim_daily_usage(now_ts)

    def _usage_today_ml(self, now_ts: float) -> float:
        self._trim_daily_usage(now_ts)
        day = datetime.fromtimestamp(now_ts).date().isoformat()
        return max(0.0, float(self.runtime.daily_usage_ml.get(day, 0.0)))

    def _average_daily_usage_ml(self, now_ts: float, days: int = 7) -> float:
        self._trim_daily_usage(now_ts)
        today = datetime.fromtimestamp(now_ts).date()
        values = []
        for offset in range(days):
            day = (today - timedelta(days=offset)).isoformat()
            values.append(max(0.0, float(self.runtime.daily_usage_ml.get(day, 0.0))))
        non_zero = [value for value in values if value > 0.0]
        if non_zero:
            return sum(non_zero) / len(non_zero)
        return 0.0

    def _trim_daily_usage(self, now_ts: float, keep_days: int = 45) -> None:
        cutoff = datetime.fromtimestamp(now_ts).date() - timedelta(days=keep_days - 1)
        self.runtime.daily_usage_ml = {
            day: max(0.0, float(value))
            for day, value in self.runtime.daily_usage_ml.items()
            if _parse_date(day) is not None and _parse_date(day) >= cutoff
        }

    def _save(self) -> None:
        if self.store is not None:
            self.store.save(self.runtime.as_payload())


def _optional_float(value: Any) -> float | None:
    if value is None or value == "":
        return None
    try:
        return float(value)
    except (TypeError, ValueError):
        return None


def _float_mapping(value: Any) -> dict[str, float]:
    if not isinstance(value, dict):
        return {}
    result: dict[str, float] = {}
    for key, raw_value in value.items():
        day = str(key)
        if _parse_date(day) is None:
            continue
        try:
            result[day] = max(0.0, float(raw_value))
        except (TypeError, ValueError):
            continue
    return result


def _parse_date(value: str):
    try:
        return datetime.fromisoformat(value).date()
    except ValueError:
        return None


def _hour_in_window(hour: int, start_hour: int, end_hour: int) -> bool:
    hour = max(0, min(23, int(hour)))
    start = max(0, min(23, int(start_hour)))
    end = max(0, min(23, int(end_hour)))
    if start == end:
        return True
    if start < end:
        return start <= hour < end
    return hour >= start or hour < end
