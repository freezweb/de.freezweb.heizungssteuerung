"""Notification logic is tested without changing any live equipment states."""
from datetime import datetime, timezone
from pathlib import Path

import jinja2
import pytest
import yaml


PACKAGE = yaml.safe_load((Path(__file__).parents[1] / 'homeassistant/packages/sunex_status.yaml').read_text())


def render(template, states, **variables):
    env = jinja2.Environment()
    env.globals.update(
        states=lambda key: states.get(key, 'unknown'),
        is_state=lambda key, expected: states.get(key, 'unknown') == expected,
        now=lambda: datetime.fromtimestamp(1000, timezone.utc),
        as_timestamp=lambda value, default=0: value.timestamp() if isinstance(value, datetime) else float(value or default),
    )
    return env.from_string(template).render(**variables).strip()


@pytest.mark.parametrize('age,expected', [(0, 'True'), (119, 'True'), (120, 'False'), (999, 'False'), (-10, 'False')])
def test_freshness(age, expected):
    template = PACKAGE['template'][0]['binary_sensor'][0]['state']
    assert render(template, {'sensor.nexus_last_seen': 1000-age}) == expected


@pytest.mark.parametrize('fault,previous,expected', [
    ('unknown', 'E03', 'False'), ('unavailable', 'E03', 'False'), ('', 'E03', 'False'),
    ('E03', 'E03', 'False'), ('E03', 'Keine gemeldeten Fehler', 'True'),
    ('E04', 'E03', 'True'), ('Keine gemeldeten Fehler', 'E03', 'True'),
    ('Keine gemeldeten Fehler', 'Keine gemeldeten Fehler', 'False'),
])
def test_fault_change_deduplication(fault, previous, expected):
    template = PACKAGE['automation'][0]['conditions'][1]['value_template']
    assert render(template, {}, fault=fault, previous=previous) == expected


@pytest.mark.parametrize('bus,fault,defrost,compressor,expected', [
    ('on','Keine gemeldeten Fehler','on','on','Abtauung'),
    ('on','E03','on','on','Stoerung'),
    ('off','E03','on','on','Busdaten fehlen'),
    ('on','unavailable','off','off','Fehlerstatus unbekannt'),
    ('on','Keine gemeldeten Fehler','off','on','Verdichter aktiv'),
    ('on','Keine gemeldeten Fehler','off','off','Bereitschaft'),
])
def test_operating_state(bus, fault, defrost, compressor, expected):
    template = PACKAGE['template'][0]['sensor'][0]['state']
    states={'binary_sensor.sunex_bus_aktuell':bus, 'sensor.sunex_fehlerstatus':fault,
            'binary_sensor.nexus_defrost':defrost, 'binary_sensor.nexus_compressor_running':compressor,
            'binary_sensor.nexus_enabled':'on'}
    assert render(template, states) == expected


@pytest.mark.parametrize('raw,expected', [
    ('primary_antifreeze','Keine gemeldeten Fehler'),
    ('secondary_antifreeze, primary_antifreeze','Keine gemeldeten Fehler'),
    ('primary_antifreeze, Er03_water_flow','Er03_water_flow'),
    ('unknown_800c_bit_7','unknown_800c_bit_7'),
])
def test_protection_flags_are_not_fault_notifications(raw, expected):
    template=PACKAGE['template'][0]['sensor'][1]['state']
    assert render(template, {'sensor.nexus_faults':raw}) == expected


@pytest.mark.parametrize('raw,primary,secondary', [(0,'False','False'),(32,'True','False'),(16,'False','True'),(48,'True','True')])
def test_separate_protection_flags(raw, primary, secondary):
    sensors=PACKAGE['template'][0]['binary_sensor']
    assert render(sensors[2]['state'], {'sensor.nexus_r_800c':str(raw)}) == primary
    assert render(sensors[3]['state'], {'sensor.nexus_r_800c':str(raw)}) == secondary


def test_notification_only_no_equipment_actions():
    def walk(node):
        if isinstance(node,dict):
            if 'action' in node:
                assert node['action'] in {'persistent_notification.create', 'persistent_notification.dismiss',
                                          'telegram_bot.send_message', 'input_text.set_value'}
            for value in node.values():walk(value)
        elif isinstance(node,list):
            for value in node:walk(value)
    walk(PACKAGE)
