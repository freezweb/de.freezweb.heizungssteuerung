import asyncio
import ast
import inspect
from types import SimpleNamespace

import pytest

import heizung.__main__ as main
from heizung.lib.prodino_modbus import ProdinoPoolSnapshot
from heizung.lib.pumpengruppe import PumpGroupSnapshot


@pytest.mark.asyncio
async def test_offline_network_jobs_do_not_block_fast_ticks(monkeypatch):
    release = asyncio.Event()
    calls = []
    async def pool_write(*args):
        calls.append('pool_write')
        await release.wait()
    async def group_write(*args):
        calls.append('group_write')
        await release.wait()
    async def group_read(*args):
        calls.append('group_read')
        return {'test': PumpGroupSnapshot(online=True)}
    class Pool:
        async def read_snapshot(self):
            calls.append('pool_read')
            return ProdinoPoolSnapshot(True, {}, {})
    monkeypatch.setattr(main, '_write_prodino_pool_modbus_outputs', pool_write)
    monkeypatch.setattr(main, '_write_pump_groups', group_write)
    monkeypatch.setattr(main, '_read_pump_groups', group_read)
    pool = asyncio.create_task(main._exchange_prodino_pool(Pool(), None, {}, None, read_status=True))
    groups = asyncio.create_task(main._exchange_pump_groups(None, {}, {}, {}, {}))
    try:
        ticks = 0
        for _ in range(10):
            await asyncio.sleep(0.005)
            ticks += 1
            assert not pool.done() and not groups.done()
        assert ticks == 10
        assert calls == ['pool_write', 'group_write']
        release.set()
        result, completed_ts = await asyncio.wait_for(pool, 1)
        assert result.online and completed_ts > 0
        assert (await asyncio.wait_for(groups, 1))['test'].online
        assert calls.index('pool_write') < calls.index('pool_read')
    finally:
        await main._cancel_io_tasks(pool, groups)


@pytest.mark.asyncio
async def test_cancel_finishes_writes_before_shutdown():
    events = []
    async def write():
        try:
            events.append('start')
            await asyncio.Event().wait()
        finally:
            await asyncio.sleep(0)
            events.append('closed')
    task = asyncio.create_task(write())
    await asyncio.sleep(0)
    await main._cancel_io_tasks(task, None)
    events.append('all_off')
    assert task.cancelled()
    assert events == ['start', 'closed', 'all_off']


@pytest.mark.asyncio
async def test_failed_write_is_not_reported_as_online(monkeypatch):
    async def write(*args):
        raise TimeoutError('offline')
    monkeypatch.setattr(main, '_write_prodino_pool_modbus_outputs', write)
    with pytest.raises(TimeoutError):
        await main._exchange_prodino_pool(SimpleNamespace(), None, {}, None, read_status=True)


@pytest.mark.asyncio
async def test_write_only_job_does_not_fake_a_fresh_input_sample(monkeypatch):
    async def write(*args):
        pass
    monkeypatch.setattr(main, '_write_prodino_pool_modbus_outputs', write)
    sample, completed = await main._exchange_prodino_pool(SimpleNamespace(), None, {}, None, read_status=False)
    assert sample is None and completed > 0


def test_main_loop_does_not_await_slow_pool_or_group_operations():
    tree = ast.parse(inspect.getsource(main.run))
    awaited = {n.value.func.id for n in ast.walk(tree)
               if isinstance(n, ast.Await) and isinstance(n.value, ast.Call)
               and isinstance(n.value.func, ast.Name)}
    assert not awaited & {'_exchange_prodino_pool', '_exchange_pump_groups',
        '_write_prodino_pool_modbus_outputs', '_write_pump_groups', '_read_pump_groups'}
    assert not any(isinstance(n, ast.Await) and isinstance(n.value, ast.Call)
        and isinstance(n.value.func, ast.Attribute) and isinstance(n.value.func.value, ast.Name)
        and n.value.func.value.id == 'pool_prodino_client' and n.value.func.attr == 'read_snapshot'
        for n in ast.walk(tree))


def test_pool_input_cache_expires():
    config = SimpleNamespace(health_timeout_s=10)
    assert main._prodino_modbus_online(100, True, config, 109)
    assert not main._prodino_modbus_online(100, True, config, 111)
    assert not main._prodino_modbus_online(100, False, config, 101)
