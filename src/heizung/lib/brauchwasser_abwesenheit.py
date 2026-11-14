"""Abwesenheitsfreigabe fuer die Brauchwasserladung."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from .state import StateStore


VALID_MODES = ("auto", "force_on", "force_off")


@dataclass(frozen=True)
class BrauchwasserAbwesenheitState:
    enabled: bool
    mode: str
    house_occupied: bool | None
    allowed: bool
    blocked: bool
    reason: str

    def as_payload(self) -> dict[str, Any]:
        return {
            "enabled": self.enabled,
            "mode": self.mode,
            "house_occupied": self.house_occupied,
            "allowed": self.allowed,
            "blocked": self.blocked,
            "reason": self.reason,
        }


class BrauchwasserAbwesenheitManager:
    def __init__(self, store: StateStore, *, enabled: bool = True, fail_open: bool = True) -> None:
        self.store = store
        self.enabled = enabled
        self.fail_open = fail_open
        raw = store.load()
        self.mode = _normalize_mode(raw.get("mode", "auto"))

    def set_mode(self, value: Any) -> bool:
        mode = _normalize_mode(value)
        if mode not in VALID_MODES:
            return False
        if mode == self.mode:
            return True
        self.mode = mode
        self.store.save({"mode": self.mode})
        return True

    def state_for(self, house_occupied: bool | None) -> BrauchwasserAbwesenheitState:
        if not self.enabled:
            return BrauchwasserAbwesenheitState(
                enabled=False,
                mode=self.mode,
                house_occupied=house_occupied,
                allowed=True,
                blocked=False,
                reason="deaktiviert",
            )
        if self.mode == "force_on":
            return BrauchwasserAbwesenheitState(
                enabled=True,
                mode=self.mode,
                house_occupied=house_occupied,
                allowed=True,
                blocked=False,
                reason="fest_ein",
            )
        if self.mode == "force_off":
            return BrauchwasserAbwesenheitState(
                enabled=True,
                mode=self.mode,
                house_occupied=house_occupied,
                allowed=False,
                blocked=True,
                reason="fest_aus",
            )
        if house_occupied is True:
            return BrauchwasserAbwesenheitState(
                enabled=True,
                mode=self.mode,
                house_occupied=house_occupied,
                allowed=True,
                blocked=False,
                reason="anwesend",
            )
        if house_occupied is False:
            return BrauchwasserAbwesenheitState(
                enabled=True,
                mode=self.mode,
                house_occupied=house_occupied,
                allowed=False,
                blocked=True,
                reason="abwesend",
            )
        return BrauchwasserAbwesenheitState(
            enabled=True,
            mode=self.mode,
            house_occupied=house_occupied,
            allowed=self.fail_open,
            blocked=not self.fail_open,
            reason="anwesenheit_unbekannt_fail_open" if self.fail_open else "anwesenheit_unbekannt_blockiert",
        )


def _normalize_mode(value: Any) -> str:
    text = str(value).strip().lower().replace(" ", "_").replace("-", "_")
    aliases = {
        "1": "force_on",
        "on": "force_on",
        "true": "force_on",
        "ein": "force_on",
        "fest_ein": "force_on",
        "forceon": "force_on",
        "0": "force_off",
        "off": "force_off",
        "false": "force_off",
        "aus": "force_off",
        "fest_aus": "force_off",
        "forceoff": "force_off",
        "automatik": "auto",
    }
    return aliases.get(text, text)
