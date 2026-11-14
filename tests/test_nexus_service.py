"""NEXUS facade regression tests; no live broker or Modbus traffic."""
import asyncio
import json
import time
from types import SimpleNamespace
from unittest.mock import AsyncMock, Mock, call

import pytest

# The Linux process lock is imported only by the production entrypoint.
from heizung import nexus_service as ns
from heizung.lib.nexus_discovery import RETIRED_ENTITIES, entities


@pytest.fixture
def factory(tmp_path, monkeypatch):
    broker = tmp_path / 'mqtt.yaml'
    broker.write_text('broker:\n  host: localhost\n')
    monkeypatch.setattr(ns.mqtt, 'Client', Mock())
    monkeypatch.setattr(ns, 'NexusTransport', Mock())

    def create(saved=None):
        path = tmp_path / 'state.json'
        if saved is not None:path.write_text(json.dumps(saved))
        service = ns.NexusService({'state_path':str(path), 'mqtt_config':str(broker),
                                  'host':'unused', 'port':502})
        service.connected = True
        service.last_good = time.time()
        service.raw = {0:1, 1:0, 2:0, 4:1, 145:38}
        service.data = {'enabled':True, 'compressor_running':True,
                        'flow_switch_closed':True, 'faults':()}
        service.read = AsyncMock()
        return service
    return create


@pytest.mark.parametrize('interlock', [True, False])
def test_old_enabled_pool_state_cannot_restore_supervisor(factory, interlock):
    now = time.time()
    s = factory({'settings':{'enabled':True, 'target_c':37.5}, 'expected':50,
                 'last_write':now, 'writes':[now], 'write_interlock':interlock})
    saved = json.loads(s.state_path.read_text())
    assert saved == {'schema_version':2, 'last_write':now, 'writes':[now],
                     'write_interlock':interlock}
    assert not hasattr(s, 'regulate') and not hasattr(s, 'settings')
    assert not hasattr(s, 'floor_controller')
    assert 'pool' not in s.state() and 'oil_isolated' not in s.state()
    assert not s.transport.mock_calls


@pytest.mark.parametrize('key', ['pool_enabled','pool_target_c','pool_gain','pool_unknown'])
def test_retired_commands_rejected_without_bus_access(factory, key):
    s = factory()
    with pytest.raises(ValueError, match='entfernt'):
        asyncio.run(s.command(key, 'ON', time.time()))
    s.read.assert_not_called()
    assert not s.transport.mock_calls


def test_discovery_preserves_catalog_and_removes_only_supervisor():
    rows = entities()
    ids = [p['unique_id'] for _,_,p in rows]
    assert len(ids) == len(set(ids))
    assert len([key for _,key,_ in rows if key.startswith('r_')]) == 314
    assert len(RETIRED_ENTITIES) == 16
    assert not set(RETIRED_ENTITIES) & {(c,k) for c,k,_ in rows}
    assert all(not k.startswith('pool_') and k != 'oil_isolated' for _,k,_ in rows)
    assert all(p['retain'] is False for _,_,p in rows if 'command_topic' in p)
    assert all(p['expire_after'] == 45 for c,_,p in rows if c in ('sensor','binary_sensor'))


def test_no_pool_subscriptions(factory):
    s = factory()
    client = Mock()
    s.on_connect(client, None, None, SimpleNamespace(is_failure=False), None)
    assert [c.args[0] for c in client.subscribe.call_args_list] == [ns.BASE+'/command/+', ns.BASE+'/circulation/state', 'homeassistant/status']


def test_retained_commands_never_replayed(factory):
    s = factory()
    s.on_message(None,None,SimpleNamespace(topic=ns.BASE+'/command/control_enabled',payload=b'ON',retain=True))
    assert s.commands.empty()


def test_generic_heating_target_still_uses_compare_before_write(factory):
    s = factory(); s.write = AsyncMock()
    asyncio.run(s.command('r_0091','39',time.time()))
    s.write.assert_awaited_once_with('set_setpoint','heating',39.0,expected=38)


@pytest.mark.parametrize('field', ['enabled','compressor_running'])
def test_service_edits_still_require_unit_and_compressor_off(factory, field):
    s = factory();s.data.update(enabled=False,compressor_running=False)
    s.data[field] = True
    with pytest.raises(ValueError,match='Service nur'):
        asyncio.run(s.command('service_edit','ON',time.time()))
    assert not s.service_allowed()


def test_service_gate_preserves_freshness_and_write_interlock(factory):
    s = factory();s.data.update(enabled=False,compressor_running=False)
    s.service_until = time.time()+600
    assert s.service_allowed()
    s.write_interlock = True
    assert not s.service_allowed()
    s.write_interlock = False;s.last_good = time.time()-60
    assert not s.service_allowed()


@pytest.mark.parametrize('change', [{'faults':('Er03',)}, {'flow_switch_closed':False}])
def test_enable_still_requires_flow_and_no_faults(factory, change):
    s = factory();s.data.update(change);s.write = AsyncMock()
    with pytest.raises(ValueError,match='Fehler oder Stroemung'):
        asyncio.run(s.command('control_enabled','ON',time.time()))
    s.write.assert_not_called()


@pytest.mark.parametrize('condition', ['stale_command','stale_data','disconnected'])
def test_freshness_gates_preserved(factory, condition):
    s = factory();received = time.time()
    if condition == 'stale_command':received -= 60
    if condition == 'stale_data':s.last_good -= 60
    if condition == 'disconnected':s.connected = False
    with pytest.raises(ValueError):asyncio.run(s.command('r_0091','39',received))
    s.read.assert_not_called()


@pytest.mark.parametrize('condition', ['interlock','budget','spacing'])
def test_write_guards_preserved(factory, condition):
    s = factory()
    if condition == 'interlock':s.write_interlock = True
    if condition == 'budget':s.writes = [time.time()]*48
    if condition == 'spacing':s.last_write = time.time()
    with pytest.raises(ValueError):asyncio.run(s.write('set_setpoint','heating',39,expected=38))
    assert not s.transport.mock_calls


def test_failed_write_keeps_durable_latch(factory):
    s = factory();s.transport.set_setpoint = AsyncMock(side_effect=OSError('unconfirmed'))
    with pytest.raises(OSError):asyncio.run(s.write('set_setpoint','heating',39,expected=38))
    assert json.loads(s.state_path.read_text())['write_interlock'] is True


def test_polling_only_retires_discovery_and_reads(factory, monkeypatch):
    s = factory();s.transport.close = AsyncMock()
    async def read_once():s.stop = True
    s.read = AsyncMock(side_effect=read_once)
    monkeypatch.setattr(ns.asyncio, 'sleep', AsyncMock())
    asyncio.run(s.run())
    s.read.assert_awaited_once()
    assert s.transport.mock_calls == [call.close()]
    tombstones = [c.args[0] for c in s.client.publish.call_args_list if c.args[1] == '']
    assert set(tombstones) == {'homeassistant/'+c+'/heizung_nexus_'+k+'/config' for c,k in RETIRED_ENTITIES}


def test_dashboard_has_no_retired_pool_controls():
    from pathlib import Path
    view = Path(__file__).parents[1] / 'homeassistant/nexus-view.json'
    content = view.read_text()
    json.loads(content)
    assert 'nexus_pool_' not in content and 'nexus_oil_isolated' not in content
    assert 'number.nexus_r_0091' in content


def test_command_receipt_does_not_pretend_device_changed(factory):
    s=factory()
    before=s.state()['controls']
    s.on_message(None,None,SimpleNamespace(topic=ns.BASE+'/command/control_enabled',payload=b'OFF',retain=False))
    assert s.command_status == {'pending':True,'message':'Empfangen: control_enabled OFF'}
    assert s.state()['controls']==before
    assert not s.transport.mock_calls


def test_followup_waits_without_removing_low_level_write_guard(factory,monkeypatch):
    s=factory();s.last_write=time.time()
    s.command=AsyncMock()
    sleep=AsyncMock()
    monkeypatch.setattr(ns.asyncio,'sleep',sleep)
    cmd=('control_enabled','ON',time.time())
    asyncio.run(s.process_command(cmd))
    sleep.assert_awaited_once()
    assert 0 < sleep.await_args.args[0] <= 5
    s.command.assert_awaited_once_with(*cmd)
    assert s.command_status['pending'] is False


def test_rejection_is_visible_and_not_retried(factory):
    s=factory();s.command=AsyncMock(side_effect=ValueError('Keine frischen Busdaten'))
    asyncio.run(s.process_command(('control_enabled','ON',time.time())))
    assert s.command_status['message']=='Abgelehnt: Keine frischen Busdaten'
    s.command.assert_awaited_once()
    assert not s.transport.mock_calls


def test_uncertain_write_stays_latched_and_is_not_retried(factory):
    s=factory();s.transport.change_operating=AsyncMock(side_effect=OSError('uncertain'))
    asyncio.run(s.process_command(('control_powerful','OFF',time.time())))
    assert s.write_interlock
    s.transport.change_operating.assert_awaited_once()
    assert s.command_status['pending'] is False


def test_switch_discovery_uses_confirmation_and_qos():
    rows=entities()
    for c,k,p in rows:
        if c=='switch' and k.startswith('control_'):
            assert p['optimistic'] is False and p['qos']==1 and p['retain'] is False
    p=next(p for c,k,p in rows if k=='command_status')
    assert p['state_topic']==ns.BASE+'/command_status'


def test_external_pump_diagnostics_do_not_disappear_with_sunex_bus():
    for key in ('circulation_reason','circulation_frost_remaining'):
        p=next(p for c,k,p in entities() if k==key)
        assert p['state_topic']==ns.BASE+'/circulation/state'
        assert p['availability_topic']=='heizung/status'
        assert p['expire_after']==45
        assert 'command_topic' not in p


def test_off_then_on_are_processed_in_order_and_preserve_current_register(factory):
    s=factory()
    s.raw[0]=65
    async def verified_write(operation, field, value, expected):
        assert operation=='change_operating' and field=='enabled'
        assert expected==s.raw[0]
        s.raw[0]=(s.raw[0] & ~1) | value
        s.data['enabled']=bool(value)
    s.write=AsyncMock(side_effect=verified_write)
    for payload in (b'OFF',b'ON'):
        s.on_message(None,None,SimpleNamespace(topic=ns.BASE+'/command/control_enabled',payload=payload,retain=False))
    async def drain():
        await s.process_command(s.commands.get_nowait())
        assert s.state()['controls']['enabled']=='OFF'
        assert s.command_status['pending'] is True
        await s.process_command(s.commands.get_nowait())
    asyncio.run(drain())
    assert s.raw[0]==65
    assert s.command_status=={'pending':False,'message':'control_enabled ON: bestaetigt'}
    assert [c.kwargs['expected'] for c in s.write.await_args_list]==[65,64]


def test_native_start_waits_for_external_circulation_before_any_write(factory):
    s=factory();s.config['external_circulation_required']=True
    s.ensure_circulation=AsyncMock(side_effect=ValueError('no pump confirmation'))
    s.write=AsyncMock()
    with pytest.raises(ValueError,match='no pump'):
        asyncio.run(s.command('control_enabled','ON',time.time()))
    s.ensure_circulation.assert_awaited_once()
    s.write.assert_not_awaited()


def test_start_handshake_uses_fresh_pump_and_pressure_then_live_flow(factory,monkeypatch):
    s=factory()
    monkeypatch.setattr(ns.time,'time',lambda:1000)
    s.circulation_status={'at':1000,'on':True,'pressure_ok':True}
    asyncio.run(s.ensure_circulation())
    s.read.assert_awaited_once()
    assert not s.transport.mock_calls
    assert any(c.args[0]==ns.BASE+'/pump_start' for c in s.client.publish.call_args_list)


@pytest.mark.parametrize('status',[None,{'at':1000,'on':False,'pressure_ok':True},
    {'at':1000,'on':True,'pressure_ok':False},{'at':990,'on':True,'pressure_ok':True}])
def test_missing_stale_or_rejected_pump_ack_cannot_enable(factory,monkeypatch,status):
    s=factory();s.circulation_status=status
    ticks=iter([0,1,16])
    monkeypatch.setattr(ns,'time',SimpleNamespace(time=lambda:1000,monotonic=lambda:next(ticks,100)))
    monkeypatch.setattr(ns.asyncio,'sleep',AsyncMock())
    with pytest.raises(ValueError,match='keine Freigabe'):
        asyncio.run(s.ensure_circulation())
    assert not s.transport.mock_calls


@pytest.mark.parametrize('faults,flow',[([],False),(['fault'],True)])
def test_pump_ack_cannot_override_missing_flow_or_device_fault(factory,monkeypatch,faults,flow):
    s=factory()
    s.data['faults']=faults
    s.data['flow_switch_closed']=flow
    s.circulation_status={'at':1000,'on':True,'pressure_ok':True}
    ticks=iter([0,1,16])
    monkeypatch.setattr(ns,'time',SimpleNamespace(time=lambda:1000,monotonic=lambda:next(ticks,100)))
    monkeypatch.setattr(ns.asyncio,'sleep',AsyncMock())
    with pytest.raises(ValueError):
        asyncio.run(s.ensure_circulation())
    s.read.assert_awaited_once()
    assert not s.transport.mock_calls
