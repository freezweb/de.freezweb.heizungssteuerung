"""Timestamped outdoor measurements from HA, separate from physical RTD inputs."""

from __future__ import annotations

import math
from dataclasses import dataclass
from typing import Any

MAX_SAMPLE_AGE_S = 6 * 60 * 60
MAX_TRANSPORT_AGE_S = 180
MAX_FUTURE_S = 60


@dataclass(frozen=True)
class OutsideTemperatureSample:
    temperature_c: float
    observed_at: float
    sent_at: float
    received_at: float

    @classmethod
    def parse(cls, payload: Any, now: float) -> OutsideTemperatureSample | None:
        if not isinstance(payload, dict):
            return None
        temperature = payload.get("temperature_c")
        observed = payload.get("observed_at")
        sent = payload.get("sent_at")
        if any(isinstance(v, bool) or not isinstance(v, (int, float)) for v in (temperature, observed, sent)):
            return None
        if not all(math.isfinite(v) for v in (temperature, observed, sent, now)):
            return None
        if not -40 <= temperature <= 60 or not -MAX_FUTURE_S <= now - observed <= MAX_SAMPLE_AGE_S:
            return None
        if not -MAX_FUTURE_S <= now - sent <= MAX_TRANSPORT_AGE_S or observed > sent + MAX_FUTURE_S:
            return None
        return cls(float(temperature), float(observed), float(sent), now)

    def is_fresh(self, now: float) -> bool:
        return (
            math.isfinite(now)
            and -MAX_FUTURE_S <= now - self.observed_at <= MAX_SAMPLE_AGE_S
            and -MAX_FUTURE_S <= now - self.sent_at <= MAX_TRANSPORT_AGE_S
            and 0 <= now - self.received_at <= MAX_TRANSPORT_AGE_S
        )
