from pathlib import Path
from types import SimpleNamespace

import pytest

from heizung.__main__ import _pool_temperature_for_control
from heizung.lib.config import AppConfig, ChannelConfig, IoMap
from heizung.lib.iohw import HardwareSnapshot
from heizung.lib.mqtt_bridge import MqttBridge
from heizung.lib.pool_storage import compute_pool_storage


def config():
    return AppConfig(root_dir=Path('.'), config_dir=Path('config'),
        io_map=IoMap(revpi={}, do={}, di={}, ai={}, ao={},
            rtd={'RTD10': ChannelConfig('RTD10', 'rtd', 'RTDValue_2', 'pool_wasser')}),
        settings={'pool': {'temperature_mqtt_max_age_s': 120}}, mqtt={}, modbus_map={})


def message(bridge, payload):
    bridge._on_message(None, None, SimpleNamespace(
        topic='heizung/pool/temperatur/state', payload=payload.encode(), retain=False))


def test_measurement_arriving_during_hardware_reads_is_fresh(monkeypatch):
    bridge = MqttBridge({'topics': {'base': 'heizung'}})
    monkeypatch.setattr('time.time', lambda: 1001.0)
    message(bridge, '34.5625')
    # Cycle started at 1000, but selection occurs after the awaited hardware reads.
    monkeypatch.setattr('time.time', lambda: 1002.0)
    actual = _pool_temperature_for_control(config(), bridge, HardwareSnapshot())
    assert actual == 34.5625
    state = compute_pool_storage(enabled=True, mode='Auto', actual_c=actual,
        target_c=35, maximum_c=55, gain=10, manual_target_c=55)
    assert state.allowed
    assert state.storage_target_c == 39.38


@pytest.mark.parametrize('invalid', ['unknown', 'unavailable', '', 'nan', 'inf', '85', '-1', '{}'])
def test_invalid_telegrams_do_not_extend_validity(monkeypatch, invalid):
    bridge = MqttBridge({'topics': {'base': 'heizung'}})
    monkeypatch.setattr('time.time', lambda: 1000.0)
    message(bridge, '34.5')
    for now in (1001, 1003, 1100, 1120, 1121):
        monkeypatch.setattr('time.time', lambda: float(now))
        message(bridge, invalid)
        assert bridge.pool_temperature_last_seen_ts == 1000
        expected = 34.5 if now <= 1120 else None
        assert _pool_temperature_for_control(config(), bridge, HardwareSnapshot()) == expected
    assert _pool_temperature_for_control(config(), bridge,
        HardwareSnapshot(rtd={'RTD10': 33.0})) == 33.0
    state = compute_pool_storage(enabled=True, mode='Auto', actual_c=None,
        target_c=35, maximum_c=55, gain=10, manual_target_c=55)
    assert not state.allowed
    message(bridge, '34.6')
    assert _pool_temperature_for_control(config(), bridge, HardwareSnapshot()) == 34.6


def test_invalid_initial_sample_does_not_enable_heating(monkeypatch):
    bridge = MqttBridge({'topics': {'base': 'heizung'}})
    monkeypatch.setattr('time.time', lambda: 1000.0)
    message(bridge, 'nan')
    assert bridge.pool_temperature_last_seen_ts is None
    assert _pool_temperature_for_control(config(), bridge, HardwareSnapshot()) is None


def test_future_timestamp_is_still_rejected():
    bridge = MqttBridge({'topics': {'base': 'heizung'}})
    bridge.pool_temperature_c = 34.5
    bridge.pool_temperature_last_seen_ts = 1200
    assert _pool_temperature_for_control(config(), bridge, HardwareSnapshot(), 1000) is None
