"""Attribute slow control-loop iterations without logging normal cycles."""
import time


class CycleTiming:
    def __init__(self, started: float, *, clock=time.monotonic):
        self.started = self.previous = started
        self.clock = clock
        self.spans: list[tuple[str, float]] = []

    def mark(self, name: str) -> None:
        now = self.clock()
        self.spans.append((name, now - self.previous))
        self.previous = now

    def report(self, logger, threshold_s: float = 0.2) -> None:
        elapsed = self.previous - self.started
        if elapsed >= threshold_s:
            logger.warning(
                "Langsamer Regelzyklus %.1f ms: %s",
                elapsed * 1000,
                ", ".join(f"{name}={seconds * 1000:.1f}ms" for name, seconds in self.spans if seconds >= 0.005),
            )
