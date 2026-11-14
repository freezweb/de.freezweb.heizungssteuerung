"""Tests do not change any live HA state or physical equipment."""
import importlib.util
import math
from datetime import datetime, timezone
from pathlib import Path

import jinja2
import pytest
import yaml

ROOT = Path(__file__).parents[1]
PACKAGE = yaml.safe_load((ROOT / 'homeassistant/packages/sunex_heat_output.yaml').read_text(encoding='utf-8'))
SENSORS = {s['name']: s for s in PACKAGE['template'][0]['sensor']}


def render(name, field='availability', **overrides):
    states = {'sensor.nexus_last_seen': 1000, 'sensor.nexus_water_outlet_temperature': 50,
              'sensor.nexus_water_inlet_temperature': 40, 'input_number.sunex_volumenstrom_annahme': 1,
              'binary_sensor.nexus_flow_switch_closed': 'on'}
    states.update(overrides)
    def numeric(value):
        try:
            return math.isfinite(float(value))
        except (ValueError, TypeError):
            return False
    def timestamp(value, default=0):
        try:
            return value.timestamp() if isinstance(value, datetime) else float(value)
        except (ValueError, TypeError):
            return default
    env = jinja2.Environment()
    env.globals.update(states=lambda e: states.get(e, 'unknown'), is_number=numeric,
                       is_state=lambda e, v: states.get(e) == v,
                       now=lambda: datetime.fromtimestamp(1000, timezone.utc), as_timestamp=timestamp)
    return env.from_string(SENSORS[name][field]).render().strip()


POWER = 'SUNEX Waermeleistung geschaetzt'


@pytest.mark.parametrize('flow,hot,cold,expected', [(1,50,40,11.63),(2,45,40,11.63),(1,35,40,-5.82),(1,40,40,0)])
def test_power_and_negative_defrost(flow,hot,cold,expected):
    values={'input_number.sunex_volumenstrom_annahme':flow,'sensor.nexus_water_outlet_temperature':hot,'sensor.nexus_water_inlet_temperature':cold}
    assert render(POWER, **values) == 'True'
    assert float(render(POWER, 'state', **values)) == pytest.approx(expected, abs=.01)


@pytest.mark.parametrize('key,value', [
    ('input_number.sunex_volumenstrom_annahme',0),('input_number.sunex_volumenstrom_annahme',-1),
    ('input_number.sunex_volumenstrom_annahme',4.03),('input_number.sunex_volumenstrom_annahme','unknown'),
    ('sensor.nexus_water_outlet_temperature','unavailable'),('sensor.nexus_water_inlet_temperature','nan'),
    ('sensor.nexus_water_inlet_temperature','inf'),('sensor.nexus_water_outlet_temperature',150),
    ('sensor.nexus_last_seen',880),('sensor.nexus_last_seen',1001),('sensor.nexus_last_seen','unknown'),
    ('binary_sensor.nexus_flow_switch_closed','off'),('binary_sensor.nexus_flow_switch_closed','unavailable')])
def test_bad_data_never_becomes_power(key,value):
    assert render(POWER, **{key:value}) == 'False'


def test_unknown_flow_is_not_zero_heat():
    values={'input_number.sunex_volumenstrom_annahme':0}
    assert render(POWER,'state',**values) == 'None'
    assert render('SUNEX Waermeleistung Status','state',**values) == 'Volumenstrom fehlt'
    assert float(render('SUNEX Spreizung','state',**values)) == 10


def test_not_tied_to_compressor_or_defrost_state():
    assert render(POWER, **{'binary_sensor.nexus_compressor_running':'off','binary_sensor.nexus_defrost':'on'}) == 'True'


def test_package_is_display_only_and_does_not_seed_a_flow():
    assert set(PACKAGE) == {'input_number','template'}
    assert 'initial' not in PACKAGE['input_number']['sunex_volumenstrom_annahme']
    assert PACKAGE['input_number']['sunex_volumenstrom_annahme']['min'] == 0


def test_dashboard_patch_idempotent_preserves_controls():
    spec=importlib.util.spec_from_file_location('display',ROOT/'tools/sunex_heat_output_dashboard.py')
    mod=importlib.util.module_from_spec(spec);spec.loader.exec_module(mod)
    original={'views':[{'path':'heizung','cards':[{'type':'picture-elements','elements':[{'type':'state-label','entity':'sensor.nexus_water_outlet_temperature'}]},
        {'title':'SUNEX NEXUS M18','content':{'type':'vertical-stack','cards':[{'type':'entities','entities':['switch.nexus_control_enabled']}]}}]}, {'path':'nexus','cards':[]}]}
    result=mod.transform(original)
    assert mod.transform(result)==result
    assert len(original['views'][0]['cards'][0]['elements'])==1
    assert result['views'][0]['cards'][1]['content']['cards'][1]==original['views'][0]['cards'][1]['content']['cards'][0]
    assert result['views'][1]['cards'][0]==mod.power_card()
    section_dashboard={'views':[{'path':'nexus','type':'sections','sections':[{'type':'grid','cards':[]}]}]}
    section_result=mod.transform(section_dashboard)
    assert section_result['views'][0]['sections'][0]['cards'][0]==mod.power_card()
    assert mod.transform(section_result)==section_result
