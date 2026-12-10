"""Pool-Fuehrungsregler fuer den zum Poolheizer umgebauten BW-Speicher."""

from dataclasses import asdict, dataclass, replace
import math
import logging
import time

log = logging.getLogger(__name__)

POOL_STORAGE_MODES = ("Auto", "Hand", "Frostschutz", "Aus")


@dataclass(frozen=True)
class PoolStorageState:
    enabled: bool
    mode: str
    actual_c: float | None
    target_c: float
    storage_target_c: float | None
    allowed: bool
    reason: str
    filtered_actual_c: float | None = None
    integral_k: float = 0.0
    control: str = "kennlinie"

    def as_payload(self):
        return asdict(self)


def compute_pool_storage(*, enabled, mode, actual_c, target_c, maximum_c,
                         gain, manual_target_c) -> PoolStorageState:
    target = max(5.0, min(40.0, float(target_c)))
    actual = None if actual_c is None else float(actual_c)
    if actual is not None and (not math.isfinite(actual) or not 0 <= actual <= 45):
        actual = None
    if not enabled or mode == "Hand":
        return PoolStorageState(enabled, mode, actual, target, float(manual_target_c),
                                True, "hand" if enabled else "nicht_eingerichtet")
    if mode == "Frostschutz":
        return PoolStorageState(True, mode, actual, target, None, False, "frostschutz_wartet")
    if mode != "Auto":
        return PoolStorageState(True, mode, actual, target, target, False, "aus")
    if actual is None:
        return PoolStorageState(True, mode, None, target, None, False, "poolmesswert_fehlt")
    maximum = max(target, min(70.0, float(maximum_c)))
    gain = max(0.0, min(20.0, float(gain)))
    storage = min(maximum, target + gain * max(0.0, target - actual))
    return PoolStorageState(True, mode, actual, target, round(storage, 2), True,
                            "ziel_erreicht" if actual >= target else "aufheizen")


class PoolStorageController:
    """Slow outer PI loop; the existing storage thermostat remains the inner loop."""

    def __init__(self, integral_time_s=7200.0, filter_time_s=60.0,
                 rise_k_min=0.5, fall_k_min=1.0, state_store=None,
                 wall_clock=time.time):
        self.integral_time_s = max(1800.0, float(integral_time_s))
        self.filter_time_s = max(1.0, float(filter_time_s))
        self.rise_k_min = max(0.01, float(rise_k_min))
        self.fall_k_min = max(0.01, float(fall_k_min))
        self.reset()
        self.state_store = state_store
        self.wall_clock = wall_clock
        self._pending = state_store.load() if state_store is not None else {}
        self._checkpoint_present = bool(self._pending)
        self._started = False
        self._last_save = None

    def _save(self, payload):
        if self.state_store is None:
            return
        try:
            self.state_store.save(payload)
        except OSError:
            log.warning("Pool PI checkpoint could not be saved", exc_info=True)
            return
        self._checkpoint_present = bool(payload)
        self._last_save = self.wall_clock()

    def _discard_checkpoint(self):
        self._pending = {}
        if self._checkpoint_present:
            self._save({})

    def _restore_checkpoint(self, actual, parameters):
        saved, self._pending = self._pending, {}
        if not saved:
            return
        try:
            age = self.wall_clock() - float(saved['saved_at'])
            integral = float(saved['integral_k'])
            previous_target = float(saved['storage_target_c'])
            previous_actual = float(saved['actual_c'])
            target, maximum, _ = parameters
            saved_target, saved_maximum, saved_gain = map(float, saved['parameters'])
            valid = (saved.get('version') == 1
                     and (saved_target, saved_gain) == (target, parameters[2])
                     and all(math.isfinite(v) for v in
                             (age, integral, previous_target, previous_actual,
                              saved_target, saved_maximum, saved_gain))
                     and 0 <= age <= 1800
                     and target <= saved_maximum <= 70.0
                     and 0 <= integral <= saved_maximum - target
                     and target <= previous_target <= saved_maximum
                     and abs(actual - previous_actual) <= 1.0)
        except (KeyError, TypeError, ValueError, OverflowError):
            valid = False
        if valid:
            self.integral_k = min(integral, maximum - target)
            self.last_target_c = min(previous_target, maximum)
        else:
            self._discard_checkpoint()

    def reset(self):
        self.integral_k = 0.0
        self.filtered_c = None
        self.last_target_c = None
        self.last_now_s = None
        self.parameters = None

    def update(self, *, now_s, permitted=True, **kwargs) -> PoolStorageState:
        state = compute_pool_storage(**kwargs)
        if not state.enabled or state.mode != "Auto" or not state.allowed:
            if self._started or not state.enabled or state.mode != "Auto":
                self._discard_checkpoint()
            self.reset()
            return state
        if not permitted:
            if self._started:
                self._discard_checkpoint()
            self.reset()
            return replace(state, allowed=False, reason="regelung_gesperrt", control="pi")
        actual = state.actual_c
        target = state.target_c
        maximum = max(target, min(70.0, float(kwargs['maximum_c'])))
        gain = max(0.0, min(20.0, float(kwargs['gain'])))
        parameters = (target, maximum, gain)
        elapsed = 0.0 if self.last_now_s is None else now_s - self.last_now_s
        maximum_only = (self.parameters is not None
                        and parameters != self.parameters
                        and (target, gain) == (self.parameters[0], self.parameters[2]))
        if elapsed < 0 or elapsed > 300 or (parameters != self.parameters and not maximum_only):
            if self.parameters is not None:
                self._discard_checkpoint()
            self.reset()
            elapsed = 0.0
        elif maximum_only:
            # A ceiling change must not erase learned heat losses or the sensor filter.
            self.integral_k = min(self.integral_k, maximum - target)
            if self.last_target_c is not None:
                self.last_target_c = min(self.last_target_c, maximum)
            self._last_save = None
        self.parameters = parameters
        self.last_now_s = now_s
        dt = min(30.0, elapsed)

        # Never smooth or rate-limit a real overtemperature out of the safety path.
        if actual >= target + 3.0:
            self._discard_checkpoint()
            self.reset()
            return replace(state, storage_target_c=target, allowed=False,
                           reason="pool_uebertemperatur", control="pi")
        # Wait for valid live input and permissions before considering restart state.
        if not self._started:
            self._started = True
            self._restore_checkpoint(actual, parameters)
        if self.filtered_c is None:
            self.filtered_c = actual
        else:
            alpha = -math.expm1(-dt / self.filter_time_s)
            self.filtered_c += alpha * (actual - self.filtered_c)
        error = target - self.filtered_c
        proportional = gain * error
        candidate = max(0.0, min(maximum - target,
            self.integral_k + gain * error * dt / self.integral_time_s))
        unconstrained = target + proportional + candidate
        # Do not accumulate heat demand while the setpoint is already saturated.
        if not (unconstrained > maximum and error > 0):
            self.integral_k = candidate
        desired = max(target, min(maximum, target + proportional + self.integral_k))
        if self.last_target_c is not None:
            desired = max(self.last_target_c - self.fall_k_min * dt / 60.0,
                          min(self.last_target_c + self.rise_k_min * dt / 60.0, desired))
        desired = max(target, min(maximum, desired))
        self.last_target_c = desired
        now = self.wall_clock()
        if self._last_save is None or now - self._last_save >= 30 or now < self._last_save:
            self._save({'version': 1, 'saved_at': now, 'parameters': list(parameters),
                        'actual_c': actual, 'integral_k': self.integral_k,
                        'storage_target_c': desired})
        return replace(state, storage_target_c=round(desired, 2),
                       filtered_actual_c=round(self.filtered_c, 3),
                       integral_k=round(self.integral_k, 3), control="pi",
                       reason="stetig_regeln")
