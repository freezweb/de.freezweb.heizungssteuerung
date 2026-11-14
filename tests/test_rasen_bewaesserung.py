from __future__ import annotations

from pathlib import Path

from heizung.lib.rasen_bewaesserung import (
    RasenBewaesserungConfig,
    RasenBewaesserungController,
    Stm8RelayBoardClient,
    Stm8RelayBoardConfig,
)
from heizung.lib.state import StateStore


class _FakeRelayClient:
    def __init__(self, *, poll_error: Exception | None = None) -> None:
        self.writes: list[tuple[int, bool, bool, bool | None]] = []
        self.polls = 0
        self.poll_error = poll_error

    async def write_relay(
        self,
        relay: int,
        on: bool,
        *,
        force: bool = False,
        expect_response: bool | None = None,
    ) -> None:
        self.writes.append((relay, on, force, expect_response))

    async def poll_status(self) -> dict[int, bool]:
        self.polls += 1
        if self.poll_error is not None:
            raise self.poll_error
        return {1: False, 2: False, 3: False, 4: False}


def _controller(path: Path, **config_overrides) -> RasenBewaesserungController:
    config = RasenBewaesserungConfig(
        enabled=True,
        relay_board=Stm8RelayBoardConfig(host="127.0.0.1"),
        **config_overrides,
    )
    return RasenBewaesserungController(config, Stm8RelayBoardClient(config.relay_board), StateStore(path))


def _set_valid_weather(
    controller: RasenBewaesserungController,
    now_ts: float,
    *,
    rain_mm: float = 0.0,
    rain_probability_pct: float = 5.0,
    temp_max_c: float = 24.0,
) -> None:
    assert controller.set_parameter("regen_vorhersage_heute_mm", rain_mm)
    assert controller.set_parameter("regen_wahrscheinlichkeit_heute_pct", rain_probability_pct)
    assert controller.set_parameter("temperatur_max_heute_c", temp_max_c)
    assert controller.set_parameter("wetter_update_ts", now_ts)


def test_weather_unknown_blocks_auto_duration(tmp_path: Path) -> None:
    controller = _controller(tmp_path / "rasen.json")

    state = controller.snapshot(1000.0)

    assert state.planned_duration_min == 0.0
    assert state.reason == "wetter_unbekannt"
    assert state.rain_forecast_today_mm is None


def test_unknown_mqtt_value_clears_weather_value(tmp_path: Path) -> None:
    controller = _controller(tmp_path / "rasen.json")
    _set_valid_weather(controller, 1000.0)

    assert controller.set_parameter("temperatur_max_heute_c", "unknown")
    state = controller.snapshot(1000.0)

    assert state.temp_max_today_c is None
    assert state.planned_duration_min == 0.0
    assert state.reason == "wetter_unbekannt"


def test_stale_weather_blocks_auto_duration(tmp_path: Path) -> None:
    now_ts = 30_000.0
    controller = _controller(tmp_path / "rasen.json", weather_max_age_h=6.0)
    _set_valid_weather(controller, now_ts - 7 * 3600)

    state = controller.snapshot(now_ts)

    assert state.planned_duration_min == 0.0
    assert state.reason == "wetterdaten_alt"


def test_forecast_rain_reduces_duration_by_probability(tmp_path: Path) -> None:
    now_ts = 10_000.0
    controller = _controller(tmp_path / "rasen.json")
    _set_valid_weather(controller, now_ts, rain_mm=4.0, rain_probability_pct=50.0, temp_max_c=22.0)

    state = controller.snapshot(now_ts)

    assert state.reason == "bewaessern"
    assert state.planned_duration_min == 15.0


def test_hot_forecast_adds_bonus_when_weather_is_valid(tmp_path: Path) -> None:
    now_ts = 10_000.0
    controller = _controller(tmp_path / "rasen.json")
    _set_valid_weather(controller, now_ts, temp_max_c=30.0)

    state = controller.snapshot(now_ts)

    assert state.reason == "bewaessern"
    assert state.planned_duration_min == 28.0


def test_likely_heavy_rain_skips_irrigation(tmp_path: Path) -> None:
    now_ts = 10_000.0
    controller = _controller(tmp_path / "rasen.json")
    _set_valid_weather(controller, now_ts, rain_mm=8.0, rain_probability_pct=80.0)

    state = controller.snapshot(now_ts)

    assert state.planned_duration_min == 0.0
    assert state.reason == "regen_erwartet"


def test_precipitation_intensity_is_integrated_into_today_rain(tmp_path: Path) -> None:
    controller = _controller(tmp_path / "rasen.json")
    controller.rain_today_mm = 0.0
    controller.rain_day = "1970-01-01"
    controller.last_precip_intensity_mm_h = 2.0
    controller.last_precip_ts = 1_000.0

    controller._integrate_precip_until(1_900.0)

    state = controller.snapshot(1_900.0)

    assert state.rain_today_mm == 0.5


def test_stale_precipitation_intensity_gap_is_not_smeared(tmp_path: Path) -> None:
    controller = _controller(tmp_path / "rasen.json")
    controller.rain_today_mm = 0.0
    controller.last_precip_intensity_mm_h = 10.0
    controller.last_precip_ts = 1_000.0

    controller._integrate_precip_until(1_000.0 + 4 * 3600)

    assert controller.rain_today_mm == 0.0


async def test_health_poll_probes_bus_when_status_read_is_disabled(tmp_path: Path) -> None:
    fake = _FakeRelayClient()
    config = RasenBewaesserungConfig(
        enabled=True,
        relay=1,
        relay_board=Stm8RelayBoardConfig(
            host="127.0.0.1",
            status_read_enabled=False,
            expect_response=False,
        ),
    )
    controller = RasenBewaesserungController(config, fake, StateStore(tmp_path / "rasen.json"))  # type: ignore[arg-type]

    await controller.poll_status()

    assert fake.polls == 0
    assert fake.writes == [(1, False, True, True)]
    assert controller.relay_online is True


async def test_disabled_comm_blink_switches_relay_four_off_once(tmp_path: Path) -> None:
    fake = _FakeRelayClient()
    config = RasenBewaesserungConfig(
        enabled=True,
        relay=1,
        comm_blink_enabled=False,
        comm_blink_relay=4,
        relay_board=Stm8RelayBoardConfig(host="127.0.0.1"),
    )
    controller = RasenBewaesserungController(config, fake, StateStore(tmp_path / "rasen.json"))  # type: ignore[arg-type]

    await controller.update_comm_blink(100.0)
    await controller.update_comm_blink(101.0)

    assert fake.writes == [(4, False, True, None)]


async def test_health_poll_falls_back_to_write_echo_when_status_read_fails(tmp_path: Path) -> None:
    fake = _FakeRelayClient(poll_error=RuntimeError("crc"))
    config = RasenBewaesserungConfig(
        enabled=True,
        relay=1,
        relay_board=Stm8RelayBoardConfig(
            host="127.0.0.1",
            status_read_enabled=True,
            expect_response=False,
        ),
    )
    controller = RasenBewaesserungController(config, fake, StateStore(tmp_path / "rasen.json"))  # type: ignore[arg-type]

    await controller.poll_status()

    assert fake.polls == 1
    assert fake.writes == [(1, False, True, True)]
    assert controller.relay_online is True
