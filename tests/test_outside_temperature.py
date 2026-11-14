import json
from pathlib import Path
from types import SimpleNamespace

import pytest

from heizung.__main__ import _outside_temperature_for_control, _publish_outside_temperature
from heizung.lib.config import AppConfig, ChannelConfig, IoMap
from heizung.lib.iohw import HardwareSnapshot
from heizung.lib.mqtt_bridge import MqttBridge
from heizung.lib.outside_temperature import OutsideTemperatureSample

NOW = 100000.0


def payload(**updates):
    return {"temperature_c": 15.2, "observed_at": NOW - 3600, "sent_at": NOW, **updates}


def message(data):
    return SimpleNamespace(topic="heizung/ha/aussentemperatur/state", payload=json.dumps(data).encode(), retain=True)


def app():
    return AppConfig(root_dir=Path('.'), config_dir=Path('config'),
                     io_map=IoMap(revpi={}, do={}, di={}, ai={}, ao={},
                                  rtd={"RTD05": ChannelConfig("RTD05", "rtd", "RTDValue_1", "aussen")}),
                     settings={}, mqtt={}, modbus_map={})


@pytest.mark.parametrize('data', [None, 15.2, '15.2', {}, payload(temperature_c=None),
    payload(temperature_c=True), payload(temperature_c=float('nan')),
    payload(temperature_c=float('inf')), payload(temperature_c=-41), payload(temperature_c=61),
    payload(observed_at=NOW-21601), payload(observed_at=NOW+61), payload(observed_at=True),
    payload(sent_at=NOW-181), payload(sent_at=NOW+61), payload(sent_at=None),
    payload(sent_at=NOW-100, observed_at=NOW)])
def test_reject_invalid_stale_or_future_payload(data):
    assert OutsideTemperatureSample.parse(data, NOW) is None


def test_expiry_does_not_renew_observation_on_heartbeat():
    sample = OutsideTemperatureSample.parse(payload(observed_at=NOW-21599), NOW)
    assert sample.is_fresh(NOW)
    assert not sample.is_fresh(NOW+2)
    assert not OutsideTemperatureSample.parse(payload(), NOW).is_fresh(NOW+181)
    assert not sample.is_fresh(NOW-1)


def test_mqtt_parsing_and_reordered_messages(monkeypatch):
    monkeypatch.setattr('heizung.lib.mqtt_bridge.time.time', lambda: NOW)
    bridge = MqttBridge({})
    bridge._on_message(None, None, message(payload()))
    first = bridge.outside_temperature
    assert first.temperature_c == 15.2
    bridge._on_message(None, None, message(payload(observed_at=NOW-3601, temperature_c=10)))
    assert bridge.outside_temperature == first
    bridge._on_message(None, None, message(payload(temperature_c='bad')))
    assert bridge.outside_temperature == first
    bridge._on_message(None, None, message({'available': False}))
    assert bridge.outside_temperature is None


def test_control_uses_ha_then_hardware_fallback_without_mutating_rtd():
    bridge = MqttBridge({})
    bridge.outside_temperature = OutsideTemperatureSample.parse(payload(), NOW)
    snapshot = HardwareSnapshot(rtd={'RTD05': 12.0})
    assert _outside_temperature_for_control(app(), bridge, snapshot, NOW) == 15.2
    assert snapshot.rtd['RTD05'] == 12
    assert _outside_temperature_for_control(app(), bridge, snapshot, NOW+181) == 12
    assert _outside_temperature_for_control(app(), bridge, HardwareSnapshot(), NOW+181) is None


def test_publishes_effective_source_and_unavailable_after_expiry():
    bridge = MqttBridge({})
    bridge.outside_temperature = OutsideTemperatureSample.parse(payload(), NOW)
    values = {}
    bridge.publish = lambda topic, value, **kw: values.update({topic: value})
    _publish_outside_temperature(bridge, app(), HardwareSnapshot(), NOW)
    assert values['heizung/temp/aussen/state'] == '15.2'
    assert values['heizung/temp/aussen/quelle'] == 'ha_wlan'
    assert values['heizung/temp/aussen/availability'] == 'online'
    _publish_outside_temperature(bridge, app(), HardwareSnapshot(), NOW+181)
    assert values['heizung/temp/aussen/state'] == ''
    assert values['heizung/temp/aussen/quelle'] == 'ungueltig'
    assert values['heizung/temp/aussen/availability'] == 'offline'


def test_subscription_is_separate_from_feedback_topic():
    bridge = MqttBridge({})
    topics = []
    client = SimpleNamespace(subscribe=topics.append)
    bridge._on_connect(client, None, None, 0)
    assert 'heizung/ha/aussentemperatur/state' in topics
    assert 'heizung/temp/aussen/state' not in topics
