import ast
import inspect
import json
from types import SimpleNamespace

import pytest
import heizung.__main__ as main
from heizung.lib.mqtt_bridge import MqttBridge, Demand
from heizung.lib.plant_observer import PlantTelemetry, TEMPERATURES, plant_state, publish_discovery

NOW = 10000.0


def packet(value=40.0):
    return {'version': 1, 'sent_at': NOW, 'samples': {
        k: {'value': value, 'observed_at': NOW-20, 'source': 'sensor.'+k} for k in TEMPERATURES}}


@pytest.mark.parametrize('value', [True, None, '40', float('nan'), float('inf'), -200, 780.9])
def test_invalid_values_are_not_zero_or_temperatures(value):
    s = PlantTelemetry.parse(packet(value), NOW)
    assert s is not None and s.value('keller_vl', NOW) is None


@pytest.mark.parametrize('offset', [-91, 16, float('nan')])
def test_old_or_future_transport_is_rejected(offset):
    p = packet(); p['sent_at'] = NOW+offset
    assert PlantTelemetry.parse(p, NOW) is None


def test_fresh_transport_does_not_refresh_old_measurement():
    p = packet(); p['samples']['keller_vl']['observed_at'] = NOW-901
    s = PlantTelemetry.parse(p, NOW)
    assert s.value('keller_vl', NOW) is None
    assert s.value('keller_rl', NOW) == 40
    assert s.value('keller_rl', NOW+91) is None


def test_configuration_is_not_a_fresh_measurement():
    p = packet()
    p['samples']['eg_bad_soll'] = {'value':22, 'observed_at':1, 'source':'number.bad_setpoint'}
    p['samples']['eg_bad_ventil_1'] = {'value':100, 'observed_at':1, 'source':'number.bad_valve'}
    s = PlantTelemetry.parse(p, NOW)
    assert s.value('eg_bad_soll', NOW) == 22
    assert s.value('eg_bad_ventil_1', NOW) is None


@pytest.mark.parametrize('value', [0, 1])
def test_unchanged_window_contact_needs_fresh_transport(value):
    p = packet()
    key = 'og_schlafzimmer_fenster_offen'
    p['samples'][key] = {'value':value, 'observed_at':1, 'source':'binary_sensor.window'}
    s = PlantTelemetry.parse(p, NOW)
    assert s.value(key, NOW) == value
    assert s.value(key, NOW+91) is None


@pytest.mark.parametrize('value', [None, True, 'on', -1, 2])
def test_invalid_window_contact_remains_missing(value):
    p = packet()
    key = 'og_schlafzimmer_fenster_offen'
    p['samples'][key] = {'value':value, 'observed_at':NOW, 'source':'binary_sensor.window'}
    s = PlantTelemetry.parse(p, NOW)
    assert s.value(key, NOW) is None


def test_mqtt_replay_cannot_refresh_or_override_newer_sample(monkeypatch):
    monkeypatch.setattr('heizung.lib.mqtt_bridge.time.time', lambda: NOW)
    mqtt = MqttBridge({})
    def send(p):
        mqtt._on_message(None, None, SimpleNamespace(topic='heizung/ha/anlage/state', payload=json.dumps(p).encode()))
    send(packet())
    s = mqtt.plant_telemetry
    send(packet(70))
    assert mqtt.plant_telemetry is s
    p = packet(70); p['sent_at'] = NOW-1
    send(p)
    assert mqtt.plant_telemetry is s
    assert mqtt.drain_commands() == []
    p = packet(None); p['sent_at'] = NOW+1
    send(p)
    assert mqtt.plant_telemetry.value('keller_vl', NOW) is None


def test_diagnostic_preserves_demand_and_never_claims_flow_or_position():
    s = PlantTelemetry.parse(packet(), NOW)
    demands = {'fbh_eg':Demand(True,31.5), 'hk_backup':Demand(True,44.5)}
    local = {'vl_sammel':60, 'fbh_eg_vl':24, 'hk_backup_vl':37}
    result = plant_state(s,local,demands,NOW)
    assert result['differences']['quelle_keller'] == 20
    assert result['status'] == 'temperaturabweichung'
    assert result['hints'] == ['fbh_eg_vorlauf_unter_soll','hk_backup_vorlauf_unter_soll','quelle_keller_temperaturdifferenz']
    assert not result['flow_measured'] and not result['mixer_positions_measured']
    assert demands['fbh_eg'].vl_soll == 31.5 and local['fbh_eg_vl'] == 24


def test_missing_sensor_is_not_healthy():
    result = plant_state(None, {'vl_sammel':780.9}, {}, NOW)
    assert result['status'] == 'messwerte_unvollstaendig'
    assert result['differences']['quelle_keller'] is None


def test_discovery_is_read_only_and_has_timeout():
    messages=[]
    publish_discovery(SimpleNamespace(base='heizung'),'homeassistant',{'identifiers':['heizung-haupt']},
                      lambda *a:messages.append(a))
    assert len(messages) == 8
    for *_,config in messages:
        assert config['expire_after'] == 90 and 'command_topic' not in config


@pytest.mark.parametrize('hand', [0,50,100])
def test_production_relay_dispatch_uses_effective_not_automatic_target(hand):
    tree = ast.parse(inspect.getsource(main.run))
    call = next(n for n in ast.walk(tree) if isinstance(n, ast.Call) and isinstance(n.func,ast.Name) and n.func.id=='_exchange_keller_relays')
    expr = ast.Expression(call.args[3])
    result = eval(compile(expr,'<production-relay-target>','eval'), {'applied_ao':{'K-AO02':hand}, 'auto_ao':{'K-AO02':100}})
    assert result == {'K-AO02':hand}
