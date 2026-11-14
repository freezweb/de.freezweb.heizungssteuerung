"""Fuehrungs-/Folgeregelung fuer die Poolbeheizung."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class PoolHeatingState:
    requested: bool
    active: bool
    target_c: float
    actual_c: float | None
    vl_soll_c: float | None
    error_k: float | None
    reason: str

    def as_payload(self) -> dict[str, bool | float | str | None]:
        return {
            "requested": self.requested,
            "active": self.active,
            "target_c": round(self.target_c, 2),
            "actual_c": None if self.actual_c is None else round(self.actual_c, 2),
            "vl_soll_c": None if self.vl_soll_c is None else round(self.vl_soll_c, 2),
            "error_k": None if self.error_k is None else round(self.error_k, 2),
            "reason": self.reason,
        }


def compute_pool_heating(
    *,
    requested: bool,
    enabled: bool,
    actual_c: float | None,
    previous_active: bool,
    target_c: float,
    hysteresis_k: float,
    vl_min_c: float,
    vl_max_c: float,
    vl_base_delta_k: float,
    vl_gain: float,
) -> PoolHeatingState:
    """Berechnet Freigabe und dynamisches VL-Soll des Poolkreises.

    Der aeussere Regler fuehrt die Pooltemperatur. Der nachgelagerte
    Vorlaufregler stellt dieses VL-Soll anschliessend am 3-Wege-Mischer ein.
    """

    target_c = max(5.0, min(40.0, float(target_c)))
    hysteresis_k = max(0.1, min(5.0, float(hysteresis_k)))
    vl_min_c = max(15.0, min(60.0, float(vl_min_c)))
    vl_max_c = max(vl_min_c, min(65.0, float(vl_max_c)))
    vl_base_delta_k = max(0.0, min(20.0, float(vl_base_delta_k)))
    vl_gain = max(0.0, min(10.0, float(vl_gain)))

    if actual_c is None or not 0.0 <= float(actual_c) <= 45.0:
        return PoolHeatingState(requested, False, target_c, None, None, None, "sensor_unplausibel")

    actual_c = float(actual_c)
    error_k = target_c - actual_c
    if not enabled:
        return PoolHeatingState(requested, False, target_c, actual_c, None, error_k, "freigabe_aus")
    if not requested:
        return PoolHeatingState(False, False, target_c, actual_c, None, error_k, "keine_anforderung")

    active = actual_c < target_c if previous_active else actual_c <= target_c - hysteresis_k
    if not active:
        reason = "ziel_erreicht" if actual_c >= target_c else "hysterese"
        return PoolHeatingState(True, False, target_c, actual_c, None, error_k, reason)

    required_vl_c = target_c + vl_base_delta_k + max(0.0, error_k) * vl_gain
    vl_soll_c = max(vl_min_c, min(vl_max_c, required_vl_c))
    return PoolHeatingState(True, True, target_c, actual_c, vl_soll_c, error_k, "heizen")
