import ast
import asyncio
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import AsyncMock

import pytest
from heizung.lib.nexus_start_guard import start_faults_clear


def primary():
    return dict(faults=['primary_antifreeze'], enabled=False,
                compressor_running=False, flow_switch_closed=True,
                pump_running=True, water_inlet_temperature=28.7,
                water_outlet_temperature=28.5)


def test_primary_warm_start():
    assert start_faults_clear(primary())


@pytest.mark.parametrize('faults', [None, '', ['secondary_antifreeze'],
    ['primary_antifreeze', 'secondary_antifreeze'], ['Er03_water_flow'],
    ['primary_antifreeze', 'Er05_high_pressure'], ['unknown_800c_bit_7']])
def test_nonbenign_or_missing_faults_block(faults):
    assert not start_faults_clear({**primary(), 'faults':faults})


@pytest.mark.parametrize('key', ['water_inlet_temperature','water_outlet_temperature'])
@pytest.mark.parametrize('value', [None, True, '28', float('nan'), float('inf'), -1, 11.9, 65.1])
def test_primary_needs_valid_warm_water(key, value):
    assert not start_faults_clear({**primary(), key:value})


@pytest.mark.parametrize('key,value', [('enabled', True),('enabled',None),
    ('compressor_running',True),('compressor_running',None),
    ('flow_switch_closed',False),('flow_switch_closed',None)])
def test_primary_needs_stopped_unit_and_flow(key, value):
    assert not start_faults_clear({**primary(),key:value})


def test_no_fault_path_preserved():
    assert start_faults_clear({'faults':[]})
    assert start_faults_clear({'faults':()})


def test_native_pump_off_does_not_prevent_external_pump_start_handshake():
    assert start_faults_clear({**primary(),'pump_running':False})


def test_command_checks_before_write_and_handshake():
    source=Path(__file__).parents[1]/'src/heizung/nexus_service.py'
    tree=ast.parse(source.read_text(encoding='utf-8'))
    klass=next(n for n in tree.body if isinstance(n,ast.ClassDef) and n.name=='NexusService')
    command=next(n for n in klass.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='command')
    ns={'time':SimpleNamespace(time=lambda:1000), 'start_faults_clear':start_faults_clear}
    exec(compile(ast.Module(body=[command],type_ignores=[]),str(source),'exec'),ns)
    obj=SimpleNamespace(connected=True,last_good=1000,data=primary(),raw={0:64},
        config={'external_circulation_required':True},read=AsyncMock(),
        write=AsyncMock(),ensure_circulation=AsyncMock(),audit=lambda *a,**k:None)
    asyncio.run(ns['command'](obj,'control_enabled','ON',1000))
    obj.ensure_circulation.assert_awaited_once()
    obj.write.assert_awaited_once_with('change_operating','enabled',1,expected=64)
    obj.data={**primary(),'faults':['secondary_antifreeze']}
    obj.write.reset_mock()
    with pytest.raises(ValueError):asyncio.run(ns['command'](obj,'control_enabled','ON',1000))
    obj.write.assert_not_awaited()
    handshake=next(n for n in klass.body if isinstance(n,ast.AsyncFunctionDef) and n.name=='ensure_circulation')
    assert any(isinstance(n,ast.Call) and isinstance(n.func,ast.Name)
               and n.func.id=='start_faults_clear' for n in ast.walk(handshake))
