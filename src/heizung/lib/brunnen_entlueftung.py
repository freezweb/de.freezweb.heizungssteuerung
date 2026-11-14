"""Bounded air purge through the pool refill valve, without changing hand modes."""

from dataclasses import dataclass
from math import isfinite

from .state import StateStore


@dataclass(frozen=True)
class PurgeResult:
    valve_open: bool = False
    failed: bool = False
    event: str | None = None


class BrunnenEntlueftung:
    def __init__(self, store: StateStore | None = None):
        self.store = store
        saved = store.load() if store else {}
        self.attempts = list(saved.get("attempts", []))
        self.cooldown_until = float(saved.get("cooldown_until", 0))
        self.low_since: float | None = None
        self.started: float | None = None
        self.good_since: float | None = None

    def update(self, *, now: float, pressure: float | None, flow: float | None,
               speed: float, allowed: bool, locked: bool, detect_s: float = 15,
               max_s: float = 60, recover_bar: float = 1.0) -> PurgeResult:
        valid = pressure is not None and isfinite(pressure) and 0 <= pressure <= 10.5
        if self.started is not None:
            if not allowed or not valid or locked:
                return self._finish(now, "abgebrochen", failed=True)
            if pressure > recover_bar:
                if self.good_since is None:
                    self.good_since = now
                if now - self.good_since >= 3:
                    return self._finish(now, "ok")
            else:
                self.good_since = None
            if now - self.started >= min(60, max(1, max_s)):
                return self._finish(now, "timeout", failed=True)
            return PurgeResult(valve_open=True)

        self.attempts = [t for t in self.attempts if now - t < 3600]
        suspect = (allowed and not locked and valid and pressure <= recover_bar
                   and speed >= 80 and flow is not None and isfinite(flow)
                   and 0 <= flow <= 2 and now >= self.cooldown_until
                   and len(self.attempts) < 3)
        if not suspect:
            self.low_since = None
            return PurgeResult()
        if self.low_since is None:
            self.low_since = now
        if now - self.low_since < max(1, detect_s):
            return PurgeResult()
        self.started = now
        self.good_since = None
        self.attempts.append(now)
        # A process restart must not immediately start another purge.
        self.cooldown_until = now + 300
        self._save()
        return PurgeResult(valve_open=True, event="start")

    def _finish(self, now: float, event: str, failed: bool = False) -> PurgeResult:
        self.started = self.low_since = self.good_since = None
        self.cooldown_until = now + 300
        self._save()
        return PurgeResult(failed=failed, event=event)

    def _save(self):
        if self.store:
            self.store.save({"attempts": self.attempts, "cooldown_until": self.cooldown_until})
