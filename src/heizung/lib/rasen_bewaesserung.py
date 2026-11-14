"""Rasenbewaesserung ueber kleines STM8/RS485-Relaisboard."""

from __future__ import annotations

import asyncio
import logging
import struct
import time
from dataclasses import dataclass
from datetime import datetime
from datetime import time as datetime_time
from typing import Any

from .state import StateStore

log = logging.getLogger(__name__)


@dataclass(frozen=True)
class Stm8RelayBoardConfig:
    host: str
    port: int = 26
    unit_id: int = 1
    protocol: str = "rtu_over_tcp"
    command_set: str = "waveshare_fc05"
    timeout_s: float = 0.5
    command_delay_s: float = 0.03
    status_read_enabled: bool = True
    expect_response: bool = True
    health_poll_interval_s: float = 1.0


@dataclass(frozen=True)
class RasenBewaesserungConfig:
    enabled: bool = False
    state_persist_path: str = "state/rasen_bewaesserung.json"
    component: str = "rasen_bewaesserung_ventil"
    virtual_channel_id: str = "V-DO-RASEN01"
    relay: int = 1
    schedule_hour: int = 4
    default_duration_min: float = 20.0
    min_duration_min: float = 3.0
    max_duration_min: float = 45.0
    rain_skip_mm: float = 8.0
    rain_min_per_mm: float = 2.5
    hot_temp_c: float = 27.0
    hot_bonus_min: float = 8.0
    weather_required: bool = True
    weather_max_age_h: float = 6.0
    forecast_rain_factor: float = 1.0
    rain_probability_skip_pct: float = 70.0
    comm_blink_enabled: bool = False
    comm_blink_relay: int = 4
    comm_blink_interval_s: float = 1.0
    topic_base: str = "heizung"
    relay_board: Stm8RelayBoardConfig = Stm8RelayBoardConfig(host="")

    @classmethod
    def from_settings(cls, settings: dict[str, Any], mqtt_base: str = "heizung") -> "RasenBewaesserungConfig":
        raw = settings.get("rasen_bewaesserung", {})
        if not isinstance(raw, dict):
            raw = {}
        board_raw = raw.get("relay_board", {})
        if not isinstance(board_raw, dict):
            board_raw = {}
        board = Stm8RelayBoardConfig(
            host=str(board_raw.get("host", raw.get("host", ""))),
            port=int(board_raw.get("port", raw.get("port", 26))),
            unit_id=int(board_raw.get("unit_id", raw.get("unit_id", 1))),
            protocol=str(board_raw.get("protocol", raw.get("protocol", "rtu_over_tcp"))).lower(),
            command_set=str(board_raw.get("command_set", raw.get("command_set", "waveshare_fc05"))).lower(),
            timeout_s=float(board_raw.get("timeout_s", raw.get("timeout_s", 0.5))),
            command_delay_s=float(board_raw.get("command_delay_s", raw.get("command_delay_s", 0.03))),
            status_read_enabled=bool(board_raw.get("status_read_enabled", raw.get("status_read_enabled", True))),
            expect_response=bool(board_raw.get("expect_response", raw.get("expect_response", True))),
            health_poll_interval_s=max(
                1.0,
                float(board_raw.get("health_poll_interval_s", raw.get("health_poll_interval_s", 1.0))),
            ),
        )
        return cls(
            enabled=bool(raw.get("enabled", False)),
            state_persist_path=str(raw.get("state_persist_path", "state/rasen_bewaesserung.json")),
            component=str(raw.get("component", "rasen_bewaesserung_ventil")),
            virtual_channel_id=str(raw.get("virtual_channel_id", "V-DO-RASEN01")),
            relay=max(1, min(4, int(raw.get("relay", 1)))),
            schedule_hour=max(0, min(23, int(raw.get("schedule_hour", 4)))),
            default_duration_min=max(0.0, float(raw.get("default_duration_min", 20.0))),
            min_duration_min=max(0.0, float(raw.get("min_duration_min", 3.0))),
            max_duration_min=max(0.0, float(raw.get("max_duration_min", 45.0))),
            rain_skip_mm=max(0.0, float(raw.get("rain_skip_mm", 8.0))),
            rain_min_per_mm=max(0.0, float(raw.get("rain_min_per_mm", 2.5))),
            hot_temp_c=float(raw.get("hot_temp_c", 27.0)),
            hot_bonus_min=max(0.0, float(raw.get("hot_bonus_min", 8.0))),
            weather_required=bool(raw.get("weather_required", True)),
            weather_max_age_h=max(0.0, float(raw.get("weather_max_age_h", 6.0))),
            forecast_rain_factor=max(0.0, float(raw.get("forecast_rain_factor", 1.0))),
            rain_probability_skip_pct=_clamp(float(raw.get("rain_probability_skip_pct", 70.0)), 0.0, 100.0),
            comm_blink_enabled=bool(raw.get("comm_blink_enabled", True)),
            comm_blink_relay=max(1, min(4, int(raw.get("comm_blink_relay", 4)))),
            comm_blink_interval_s=max(0.2, float(raw.get("comm_blink_interval_s", 1.0))),
            topic_base=str(raw.get("topic_base", mqtt_base)).strip("/"),
            relay_board=board,
        )


@dataclass(frozen=True)
class RasenBewaesserungState:
    active: bool
    auto_enabled: bool
    duration_min: float
    planned_duration_min: float
    remaining_s: float
    reason: str
    rain_yesterday_mm: float | None
    rain_today_mm: float | None
    rain_forecast_today_mm: float | None
    rain_probability_today_pct: float | None
    temp_max_today_c: float | None
    weather_updated_ts: float | None
    weather_age_h: float | None
    last_start_ts: float | None
    last_stop_ts: float | None
    last_duration_min: float
    last_reason: str
    last_day_done: str
    relay_online: bool | None
    relay_error: str

    def as_payload(self) -> dict[str, Any]:
        return {
            "active": self.active,
            "auto_enabled": self.auto_enabled,
            "duration_min": round(self.duration_min, 2),
            "planned_duration_min": round(self.planned_duration_min, 2),
            "remaining_s": round(self.remaining_s, 1),
            "reason": self.reason,
            "rain_yesterday_mm": _round_optional(self.rain_yesterday_mm, 2),
            "rain_today_mm": _round_optional(self.rain_today_mm, 2),
            "rain_forecast_today_mm": _round_optional(self.rain_forecast_today_mm, 2),
            "rain_probability_today_pct": _round_optional(self.rain_probability_today_pct, 1),
            "temp_max_today_c": self.temp_max_today_c,
            "weather_updated_ts": self.weather_updated_ts,
            "weather_age_h": _round_optional(self.weather_age_h, 2),
            "last_start_ts": self.last_start_ts,
            "last_stop_ts": self.last_stop_ts,
            "last_duration_min": round(self.last_duration_min, 2),
            "last_reason": self.last_reason,
            "last_day_done": self.last_day_done,
            "relay_online": self.relay_online,
            "relay_error": self.relay_error,
        }


class Stm8RelayBoardClient:
    """Kleines 4-fach STM8-Relaisboard.

    Es gibt mindestens zwei Varianten im Umlauf:
    - waveshare_fc05: FC05 auf Coil-Adresse 0-basiert, Status per FC01.
    - amazon_fc06: FC06, Register 0x0001, Kanal im High-Byte.
    """

    def __init__(self, config: Stm8RelayBoardConfig) -> None:
        self.config = config
        self._last_relay_states: dict[int, bool] = {}
        self._transaction_id = 0

    async def write_relay(
        self,
        relay: int,
        on: bool,
        *,
        force: bool = False,
        expect_response: bool | None = None,
    ) -> None:
        if relay < 1 or relay > 4:
            raise ValueError(f"STM8-Relaisnummer ausserhalb 1..4: {relay}")
        if not force and self._last_relay_states.get(relay) is on:
            return
        if self.config.command_set in {"waveshare", "waveshare_fc05", "fc05"}:
            pdu = bytes([0x05]) + struct.pack(">HH", relay - 1, 0xFF00 if on else 0x0000)
        elif self.config.command_set in {"amazon", "amazon_fc06", "fc06"}:
            value = (relay << 8) | (0x00 if on else 0x01)
            pdu = bytes([0x06]) + struct.pack(">HH", 0x0001, value)
        else:
            raise RuntimeError(f"Unbekannter STM8-Relaisboard-Befehlssatz: {self.config.command_set}")
        response = await self._request(pdu, expected_len=8, expect_response=expect_response)
        if response[1] & 0x80:
            raise RuntimeError(f"STM8-Relaisboard Modbus Exception {response[2]}")
        self._last_relay_states[relay] = on

    async def all_off(self) -> None:
        if self.config.command_set in {"waveshare", "waveshare_fc05", "fc05"}:
            try:
                for relay in range(1, 5):
                    pdu = bytes([0x05]) + struct.pack(">HH", relay - 1, 0x0000)
                    await self._request(pdu, expected_len=8)
                    await asyncio.sleep(self.config.command_delay_s)
            finally:
                for relay in range(1, 5):
                    self._last_relay_states[relay] = False
            return
        else:
            pdu = bytes([0x06]) + struct.pack(">HH", 0x0001, 0x0000)
        try:
            await self._request(pdu, expected_len=8)
        finally:
            for relay in range(1, 5):
                self._last_relay_states[relay] = False

    async def poll_status(self) -> dict[int, bool]:
        if not self.config.status_read_enabled:
            return dict(self._last_relay_states)
        if self.config.command_set in {"waveshare", "waveshare_fc05", "fc05"}:
            pdu = bytes([0x01]) + struct.pack(">HH", 0x0000, 0x0008)
            response = await self._request(pdu, expected_len=6, expect_response=True)
            if response[1] & 0x80:
                raise RuntimeError(f"STM8-Relaisboard Modbus Exception {response[2]}")
            if response[1] != 0x01 or response[2] < 1:
                raise RuntimeError("STM8-Relaisboard FC01 Statusantwort ungueltig")
            raw = response[3]
            states = {relay: bool(raw & (1 << (relay - 1))) for relay in range(1, 5)}
            self._last_relay_states.update(states)
            return states
        pdu = bytes([0x03]) + struct.pack(">HH", 0x0001, 0x0001)
        response = await self._request(pdu, expected_len=7, expect_response=True)
        if response[1] & 0x80:
            raise RuntimeError(f"STM8-Relaisboard Modbus Exception {response[2]}")
        if response[1] != 0x03 or response[2] < 2:
            raise RuntimeError("STM8-Relaisboard Statusantwort ungueltig")
        raw = struct.unpack(">H", response[3:5])[0]
        states = {relay: bool(raw & (1 << (relay - 1))) for relay in range(1, 5)}
        self._last_relay_states.update(states)
        return states

    async def _request(self, pdu: bytes, *, expected_len: int, expect_response: bool | None = None) -> bytes:
        if not self.config.host:
            raise RuntimeError("STM8-Relaisboard Host ist nicht konfiguriert")
        if self.config.protocol in {"modbus_tcp", "modbus"}:
            return await self._request_modbus_tcp(pdu, expect_response=expect_response)
        return await self._request_rtu_over_tcp(pdu, expected_len=expected_len, expect_response=expect_response)

    async def _request_rtu_over_tcp(
        self,
        pdu: bytes,
        *,
        expected_len: int,
        expect_response: bool | None = None,
    ) -> bytes:
        frame = bytes([self.config.unit_id]) + pdu
        frame += _modbus_crc(frame)
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(self.config.host, self.config.port),
            self.config.timeout_s,
        )
        try:
            writer.write(frame)
            await asyncio.wait_for(writer.drain(), self.config.timeout_s)
            should_expect_response = self.config.expect_response if expect_response is None else expect_response
            if not should_expect_response:
                return frame
            response = await asyncio.wait_for(reader.readexactly(expected_len), self.config.timeout_s)
        finally:
            writer.close()
            await writer.wait_closed()
        if len(response) < 4:
            raise RuntimeError("STM8-Relaisboard Antwort zu kurz")
        payload, crc = response[:-2], response[-2:]
        if _modbus_crc(payload) != crc:
            if pdu[:1] in {b"\x05", b"\x06"} and payload == bytes([self.config.unit_id]) + pdu:
                log.debug("STM8-Relaisboard Schreib-Echo mit ungueltigem CRC akzeptiert")
            else:
                raise RuntimeError("STM8-Relaisboard Modbus-CRC ungueltig")
        if payload[0] != self.config.unit_id:
            raise RuntimeError(f"STM8-Relaisboard falsche Unit-ID: {payload[0]}")
        return payload

    async def _request_modbus_tcp(self, pdu: bytes, *, expect_response: bool | None = None) -> bytes:
        self._transaction_id = (self._transaction_id + 1) & 0xFFFF
        packet = struct.pack(">HHHB", self._transaction_id, 0, len(pdu) + 1, self.config.unit_id) + pdu
        reader, writer = await asyncio.wait_for(
            asyncio.open_connection(self.config.host, self.config.port),
            self.config.timeout_s,
        )
        try:
            writer.write(packet)
            await asyncio.wait_for(writer.drain(), self.config.timeout_s)
            should_expect_response = self.config.expect_response if expect_response is None else expect_response
            if not should_expect_response:
                return bytes([self.config.unit_id]) + pdu
            header = await asyncio.wait_for(reader.readexactly(7), self.config.timeout_s)
            transaction_id, protocol_id, length, unit_id = struct.unpack(">HHHB", header)
            if transaction_id != self._transaction_id or protocol_id != 0 or length < 2:
                raise RuntimeError("STM8-Relaisboard Modbus-TCP Header ungueltig")
            pdu_response = await asyncio.wait_for(reader.readexactly(length - 1), self.config.timeout_s)
        finally:
            writer.close()
            await writer.wait_closed()
        if unit_id != self.config.unit_id:
            raise RuntimeError(f"STM8-Relaisboard falsche Unit-ID in Modbus-TCP Antwort: {unit_id}")
        return bytes([unit_id]) + pdu_response


class RasenBewaesserungController:
    def __init__(self, config: RasenBewaesserungConfig, client: Stm8RelayBoardClient, store: StateStore) -> None:
        self.config = config
        self.client = client
        self.store = store
        raw = store.load()
        self.auto_enabled = bool(raw.get("auto_enabled", True))
        self.duration_min = _float(raw.get("duration_min"), config.default_duration_min)
        self.rain_yesterday_mm = _optional_non_negative_float(raw.get("rain_yesterday_mm"))
        self.rain_today_mm = _optional_non_negative_float(raw.get("rain_today_mm"))
        self.rain_day = str(raw.get("rain_day") or datetime.now().strftime("%Y-%m-%d"))
        self.last_precip_intensity_mm_h = _optional_non_negative_float(raw.get("last_precip_intensity_mm_h"))
        self.last_precip_ts = _optional_float(raw.get("last_precip_ts"))
        self.rain_forecast_today_mm = _optional_non_negative_float(raw.get("rain_forecast_today_mm"))
        self.rain_probability_today_pct = _optional_clamped_float(raw.get("rain_probability_today_pct"), 0.0, 100.0)
        self.temp_max_today_c = _optional_float(raw.get("temp_max_today_c"))
        self.weather_updated_ts = _optional_float(raw.get("weather_updated_ts"))
        self.last_start_ts = _optional_float(raw.get("last_start_ts"))
        self.last_stop_ts = _optional_float(raw.get("last_stop_ts"))
        self.last_duration_min = _float(raw.get("last_duration_min"), 0.0)
        self.last_reason = str(raw.get("last_reason", "noch_nicht_gelaufen"))
        self.last_day_done = str(raw.get("last_day_done", ""))
        self._active_until_ts: float | None = _optional_float(raw.get("active_until_ts"))
        self._active = bool(raw.get("active", False)) and self._active_until_ts is not None
        self._last_relay_on: bool | None = None
        self._last_comm_blink_on: bool | None = None
        self.relay_online: bool | None = None
        self.relay_error = ""

    def compute_auto(self, now_ts: float) -> bool:
        now = datetime.fromtimestamp(now_ts)
        self._roll_rain_day(now_ts)
        today = now.strftime("%Y-%m-%d")
        if self._active and self._active_until_ts is not None and now_ts >= self._active_until_ts:
            self._active = False
            self._active_until_ts = None
            self.last_stop_ts = now_ts
            self.last_reason = "laufzeit_abgelaufen"
            self._persist()
        if (
            self.config.enabled
            and self.auto_enabled
            and not self._active
            and now.hour == self.config.schedule_hour
            and self.last_day_done != today
        ):
            duration, reason = self._planned_duration(now_ts)
            self.last_day_done = today
            if duration > 0:
                self._start_internal(now_ts, duration, reason=f"auto_{reason}")
            else:
                self.last_reason = f"uebersprungen_{reason}"
                self.last_duration_min = 0.0
                self._persist()
        return self._active and self.config.enabled

    async def write_applied(self, on: bool) -> None:
        await self._write_relay(bool(on) and self.config.enabled)

    async def update(self, now_ts: float) -> RasenBewaesserungState:
        desired = self.compute_auto(now_ts)
        await self.write_applied(desired)
        await self.update_comm_blink(now_ts)
        return self.snapshot(now_ts)

    async def update_comm_blink(self, now_ts: float) -> None:
        if not self.config.enabled or self.config.comm_blink_relay == self.config.relay:
            return
        if not self.config.comm_blink_enabled:
            if self._last_comm_blink_on is not False:
                await self.client.write_relay(self.config.comm_blink_relay, False, force=True)
                self._last_comm_blink_on = False
            return
        tick = int(now_ts / self.config.comm_blink_interval_s)
        on = tick % 2 == 0
        if self._last_comm_blink_on is on:
            return
        try:
            await self.client.write_relay(self.config.comm_blink_relay, on)
            self._last_comm_blink_on = on
            self.relay_online = True
            self.relay_error = ""
        except Exception as exc:
            self.relay_online = False
            self.relay_error = str(exc)
            raise

    async def poll_status(self) -> None:
        if not self.config.enabled:
            return
        desired = self._last_relay_on
        if desired is None:
            desired = self._active and self.config.enabled
        if self.config.relay_board.status_read_enabled:
            try:
                await self.client.poll_status()
            except Exception as exc:
                log.debug("STM8-Relaisboard Statuslesen fehlgeschlagen, pruefe per Schreib-Echo: %s", exc)
                await self.client.write_relay(
                    self.config.relay,
                    bool(desired),
                    force=True,
                    expect_response=True,
                )
        else:
            await self.client.write_relay(
                self.config.relay,
                bool(desired),
                force=True,
                expect_response=True,
            )
        self.relay_online = True
        self.relay_error = ""

    async def start(self, now_ts: float, duration_min: float | None = None, *, reason: str = "manuell", apply_output: bool = True) -> None:
        self._start_internal(now_ts, duration_min, reason=reason)
        if apply_output:
            await self._write_relay(True)

    def _start_internal(self, now_ts: float, duration_min: float | None = None, *, reason: str = "manuell") -> None:
        duration = _clamp(
            self.duration_min if duration_min is None else float(duration_min),
            max(0.1, self.config.min_duration_min),
            max(self.config.min_duration_min, self.config.max_duration_min),
        )
        self.last_start_ts = now_ts
        self.last_duration_min = duration
        self.last_reason = reason
        self._active = True
        self._active_until_ts = now_ts + duration * 60.0
        self._persist()

    async def stop(self, now_ts: float, *, reason: str = "manuell_stopp", apply_output: bool = True) -> None:
        await self._set_active(False, now_ts, reason, apply_output=apply_output)

    def set_parameter(self, name: str, value: Any) -> bool:
        if name == "auto":
            self.auto_enabled = _as_bool(value)
        elif name == "dauer_min":
            self.duration_min = _clamp(_float(value, self.duration_min), 0.1, self.config.max_duration_min)
        elif name == "regen_gestern_mm":
            self.rain_yesterday_mm = _optional_non_negative_float(value)
        elif name == "regen_heute_mm":
            self.rain_today_mm = _optional_non_negative_float(value)
            self.rain_day = datetime.now().strftime("%Y-%m-%d")
        elif name in {"regen_intensitaet_mm_h", "niederschlag_intensitaet_mm_h"}:
            self._update_precip_intensity(value, time.time())
        elif name == "regen_vorhersage_heute_mm":
            self.rain_forecast_today_mm = _optional_non_negative_float(value)
        elif name == "regen_wahrscheinlichkeit_heute_pct":
            self.rain_probability_today_pct = _optional_clamped_float(value, 0.0, 100.0)
        elif name == "temperatur_max_heute_c":
            self.temp_max_today_c = _optional_float(value)
        elif name in {"wetter_update_ts", "wetter_aktualisiert_ts"}:
            self.weather_updated_ts = _optional_float(value)
        else:
            return False
        self._persist()
        return True

    def snapshot(self, now_ts: float | None = None) -> RasenBewaesserungState:
        now_ts = time.time() if now_ts is None else now_ts
        self._roll_rain_day(now_ts)
        remaining_s = max(0.0, (self._active_until_ts or now_ts) - now_ts) if self._active else 0.0
        planned, reason = self._planned_duration(now_ts)
        return RasenBewaesserungState(
            active=self._active,
            auto_enabled=self.auto_enabled,
            duration_min=self.duration_min,
            planned_duration_min=planned,
            remaining_s=remaining_s,
            reason=self.last_reason if self._active else reason,
            rain_yesterday_mm=self.rain_yesterday_mm,
            rain_today_mm=self.rain_today_mm,
            rain_forecast_today_mm=self.rain_forecast_today_mm,
            rain_probability_today_pct=self.rain_probability_today_pct,
            temp_max_today_c=self.temp_max_today_c,
            weather_updated_ts=self.weather_updated_ts,
            weather_age_h=self._weather_age_h(now_ts),
            last_start_ts=self.last_start_ts,
            last_stop_ts=self.last_stop_ts,
            last_duration_min=self.last_duration_min,
            last_reason=self.last_reason,
            last_day_done=self.last_day_done,
            relay_online=self.relay_online,
            relay_error=self.relay_error,
        )

    async def all_off(self) -> None:
        self._active = False
        self._active_until_ts = None
        await self.client.write_relay(self.config.relay, False, force=True)
        if self.config.comm_blink_relay != self.config.relay:
            await self.client.write_relay(self.config.comm_blink_relay, False, force=True)
            self._last_comm_blink_on = False
        self._last_relay_on = False
        self._persist()

    async def _set_active(self, active: bool, now_ts: float, reason: str, *, apply_output: bool = True) -> None:
        self._active = active
        if not active:
            self._active_until_ts = None
            self.last_stop_ts = now_ts
        self.last_reason = reason
        self._persist()
        if apply_output:
            await self._write_relay(active)

    async def _write_relay(self, on: bool) -> None:
        if self._last_relay_on is on:
            return
        try:
            await self.client.write_relay(self.config.relay, on)
            self._last_relay_on = on
            self.relay_online = True
            self.relay_error = ""
        except Exception as exc:
            self.relay_online = False
            self.relay_error = str(exc)
            raise

    def _planned_duration(self, now_ts: float | None = None) -> tuple[float, str]:
        weather_problem = self._weather_problem(time.time() if now_ts is None else now_ts)
        if weather_problem is not None:
            return 0.0, weather_problem
        observed_rain_mm = sum(
            value for value in (self.rain_yesterday_mm, self.rain_today_mm) if value is not None
        )
        forecast_rain_mm = self.rain_forecast_today_mm or 0.0
        forecast_probability = self.rain_probability_today_pct or 0.0
        forecast_weight = forecast_probability / 100.0
        rain_mm = observed_rain_mm + forecast_rain_mm * forecast_weight * self.config.forecast_rain_factor
        if (
            self.config.rain_skip_mm > 0
            and forecast_rain_mm >= self.config.rain_skip_mm
            and forecast_probability >= self.config.rain_probability_skip_pct
        ):
            return 0.0, "regen_erwartet"
        if self.config.rain_skip_mm > 0 and rain_mm >= self.config.rain_skip_mm:
            return 0.0, "regen_genug"
        duration = self.duration_min - rain_mm * self.config.rain_min_per_mm
        if self.temp_max_today_c is not None and self.temp_max_today_c >= self.config.hot_temp_c:
            duration += self.config.hot_bonus_min
        duration = _clamp(duration, 0.0, self.config.max_duration_min)
        if duration < self.config.min_duration_min:
            return 0.0, "dauer_zu_kurz"
        return duration, "bewaessern"

    def _weather_problem(self, now_ts: float) -> str | None:
        if not self.config.weather_required:
            return None
        if (
            self.rain_forecast_today_mm is None
            or self.rain_probability_today_pct is None
            or self.temp_max_today_c is None
            or self.weather_updated_ts is None
        ):
            return "wetter_unbekannt"
        if self.weather_updated_ts > now_ts + 300:
            return "wetterdaten_zeitfehler"
        if self.config.weather_max_age_h > 0 and now_ts - self.weather_updated_ts > self.config.weather_max_age_h * 3600.0:
            return "wetterdaten_alt"
        return None

    def _weather_age_h(self, now_ts: float) -> float | None:
        if self.weather_updated_ts is None:
            return None
        return max(0.0, (now_ts - self.weather_updated_ts) / 3600.0)

    def _update_precip_intensity(self, value: Any, now_ts: float) -> None:
        intensity = _optional_non_negative_float(value)
        if intensity is None:
            return
        self._integrate_precip_until(now_ts)
        self.last_precip_intensity_mm_h = intensity
        self.last_precip_ts = now_ts

    def _roll_rain_day(self, now_ts: float) -> None:
        today = datetime.fromtimestamp(now_ts).strftime("%Y-%m-%d")
        if self.rain_day == today:
            return
        yesterday = (self.rain_today_mm or 0.0) if self.rain_day else None
        self.rain_yesterday_mm = yesterday
        self.rain_today_mm = 0.0
        self.rain_day = today
        self.last_precip_ts = now_ts
        self._persist()

    def _integrate_precip_until(self, now_ts: float) -> None:
        if self.last_precip_intensity_mm_h is None or self.last_precip_ts is None:
            return
        if now_ts <= self.last_precip_ts:
            return
        elapsed_s = now_ts - self.last_precip_ts
        # If Home Assistant or DWD was down for a long time, do not smear one stale
        # intensity across many hours. The normal update cadence is 30 minutes.
        if elapsed_s > 3 * 3600:
            self._roll_rain_day(now_ts)
            self.last_precip_ts = now_ts
            return

        start_dt = datetime.fromtimestamp(self.last_precip_ts)
        end_dt = datetime.fromtimestamp(now_ts)
        if start_dt.date() == end_dt.date():
            self._add_rain_mm(self.last_precip_intensity_mm_h * elapsed_s / 3600.0)
            self.last_precip_ts = now_ts
            return

        midnight = datetime.combine(end_dt.date(), datetime_time.min).timestamp()
        before_midnight_s = max(0.0, midnight - self.last_precip_ts)
        after_midnight_s = max(0.0, now_ts - midnight)
        self._add_rain_mm(self.last_precip_intensity_mm_h * before_midnight_s / 3600.0)
        self.rain_yesterday_mm = self.rain_today_mm or 0.0
        self.rain_today_mm = 0.0
        self.rain_day = end_dt.strftime("%Y-%m-%d")
        self._add_rain_mm(self.last_precip_intensity_mm_h * after_midnight_s / 3600.0)
        self.last_precip_ts = now_ts

    def _add_rain_mm(self, rain_mm: float) -> None:
        if rain_mm <= 0:
            if self.rain_today_mm is None:
                self.rain_today_mm = 0.0
            return
        self.rain_today_mm = (self.rain_today_mm or 0.0) + rain_mm

    def _persist(self) -> None:
        self.store.save(
            {
                "active": self._active,
                "active_until_ts": self._active_until_ts,
                "auto_enabled": self.auto_enabled,
                "duration_min": self.duration_min,
                "rain_yesterday_mm": self.rain_yesterday_mm,
                "rain_today_mm": self.rain_today_mm,
                "rain_day": self.rain_day,
                "last_precip_intensity_mm_h": self.last_precip_intensity_mm_h,
                "last_precip_ts": self.last_precip_ts,
                "rain_forecast_today_mm": self.rain_forecast_today_mm,
                "rain_probability_today_pct": self.rain_probability_today_pct,
                "temp_max_today_c": self.temp_max_today_c,
                "weather_updated_ts": self.weather_updated_ts,
                "last_start_ts": self.last_start_ts,
                "last_stop_ts": self.last_stop_ts,
                "last_duration_min": self.last_duration_min,
                "last_reason": self.last_reason,
                "last_day_done": self.last_day_done,
            }
        )


def _modbus_crc(data: bytes) -> bytes:
    crc = 0xFFFF
    for byte in data:
        crc ^= byte
        for _ in range(8):
            if crc & 0x0001:
                crc = (crc >> 1) ^ 0xA001
            else:
                crc >>= 1
    return struct.pack("<H", crc)


def _as_bool(value: Any) -> bool:
    if isinstance(value, dict):
        for key in ("aktiv", "enabled", "state", "value"):
            if key in value:
                return _as_bool(value[key])
    if isinstance(value, str):
        return value.strip().lower() in {"1", "true", "on", "yes", "ja", "ein"}
    return bool(value)


def _float(value: Any, default: float) -> float:
    try:
        return float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return default


def _optional_float(value: Any) -> float | None:
    if value in (None, ""):
        return None
    if isinstance(value, str) and value.strip().lower() in {"unknown", "unavailable", "none", "null", "nan"}:
        return None
    try:
        parsed = float(str(value).replace(",", "."))
    except (TypeError, ValueError):
        return None
    if parsed != parsed:
        return None
    return parsed


def _optional_non_negative_float(value: Any) -> float | None:
    parsed = _optional_float(value)
    if parsed is None:
        return None
    return max(0.0, parsed)


def _optional_clamped_float(value: Any, low: float, high: float) -> float | None:
    parsed = _optional_float(value)
    if parsed is None:
        return None
    return _clamp(parsed, low, high)


def _round_optional(value: float | None, ndigits: int) -> float | None:
    if value is None:
        return None
    return round(value, ndigits)


def _clamp(value: float, low: float, high: float) -> float:
    return max(low, min(high, value))
