"""Zeitliche Schaltbestaetigung nur fuer den Pool-Bestandsspeicher."""

from dataclasses import replace
import math

from .brauchwasser import BrauchwasserState


class PoolStorageCycle:
    def __init__(self, start_confirm_s=30.0, stop_confirm_s=30.0, min_off_s=120.0):
        self.start_confirm_s = max(0.0, float(start_confirm_s))
        self.stop_confirm_s = max(0.0, float(stop_confirm_s))
        self.min_off_s = max(0.0, float(min_off_s))
        self.active = False
        self._off_since = None
        self._pending = None
        self._pending_since = None
        self._last_now = None

    def reset(self, now_s):
        self.active = False
        self._off_since = now_s
        self._pending = None
        self._pending_since = None
        self._last_now = now_s

    def apply(self, state: BrauchwasserState, *, now_s: float, permitted=True):
        if self._last_now is not None and now_s < self._last_now:
            self.reset(now_s)
        self._last_now = now_s
        if self._off_since is None:
            self._off_since = now_s

        normal = state.reason in {
            'warte', 'soll_erreicht', 'hysterese_halten', 'unter_einschaltschwelle',
        }
        valid = state.temp_oben_c is not None and math.isfinite(state.temp_oben_c)
        # Only normal thermostat changes may wait. Faults and explicit disable never do.
        blocked = not permitted or not state.enabled or not normal or not valid
        overshoot = valid and state.temp_oben_c >= state.soll_c + 2.0
        if blocked or overshoot:
            if self.active:
                self._off_since = now_s
            self.active = False
            self._pending = None
            self._pending_since = None
            reason = state.reason
            if not permitted and normal:
                reason = 'pool_speicher_schutzsperre'
            elif overshoot and not blocked:
                reason = 'pool_speicher_temperaturgrenze'
            return replace(state, active=False, reason=reason)

        if state.active == self.active:
            self._pending = None
            self._pending_since = None
            return state
        if self._pending != state.active:
            self._pending = state.active
            self._pending_since = now_s
        if not self.active and now_s - self._off_since < self.min_off_s:
            return replace(state, active=False, reason='pool_speicher_wiedereinschaltsperre')
        delay = self.stop_confirm_s if self.active else self.start_confirm_s
        if now_s - self._pending_since < delay:
            reason = 'pool_speicher_ausschalt_bestaetigung' if self.active else 'pool_speicher_einschalt_bestaetigung'
            return replace(state, active=self.active, reason=reason)

        self.active = state.active
        if not self.active:
            self._off_since = now_s
        self._pending = None
        self._pending_since = None
        return state
