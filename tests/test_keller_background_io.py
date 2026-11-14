import ast
import asyncio
import inspect
from unittest.mock import AsyncMock

import pytest

import heizung.__main__ as main


@pytest.mark.asyncio
async def test_slow_relay_job_leaves_fast_loop_running():
    release = asyncio.Event()
    calls = []

    class Client:
        async def write_outputs(self, *args):
            calls.append('write')
            await release.wait()

        async def poll_status(self):
            calls.append('poll')

    task = asyncio.create_task(main._exchange_keller_relays(Client(), None, {}, {}, {}, read_status=True))
    try:
        for _ in range(10):
            await asyncio.sleep(0.005)
            assert not task.done()
        assert calls == ['write']
        release.set()
        assert await asyncio.wait_for(task, 1) > 0
        assert calls == ['write', 'poll']
    finally:
        await main._cancel_io_tasks(task)


@pytest.mark.asyncio
async def test_write_only_cannot_refresh_status_age():
    client = AsyncMock()
    assert await main._exchange_keller_relays(client, None, {}, {}, {}, read_status=False) is None
    client.poll_status.assert_not_awaited()


@pytest.mark.asyncio
@pytest.mark.parametrize('operation', ['write_outputs', 'poll_status'])
async def test_failed_operation_cannot_report_fresh_status(operation):
    client = AsyncMock()
    getattr(client, operation).side_effect = TimeoutError('offline')
    with pytest.raises(TimeoutError):
        await main._exchange_keller_relays(client, None, {}, {}, {}, read_status=True)


@pytest.mark.asyncio
async def test_shutdown_waits_for_cancel_before_all_off():
    calls = []

    class Client:
        async def write_outputs(self, *args):
            try:
                calls.append('write')
                await asyncio.Event().wait()
            finally:
                await asyncio.sleep(0)
                calls.append('connection_closed')

        async def all_off(self):
            calls.append('all_off')

    client = Client()
    task = asyncio.create_task(main._exchange_keller_relays(client, None, {}, {}, {}, read_status=True))
    await asyncio.sleep(0)
    await main._cancel_io_tasks(task)
    await client.all_off()
    assert calls == ['write', 'connection_closed', 'all_off']


def test_production_loop_schedules_one_job_without_awaiting_relay_io():
    source = inspect.getsource(main.run)
    tree = ast.parse(source)
    for n in ast.walk(tree):
        if isinstance(n, ast.Await) and isinstance(n.value, ast.Call):
            f = n.value.func
            assert not (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                        and f.value.id == 'keller_relay_client' and f.attr in {'write_outputs', 'poll_status'})
    assert 'and keller_relay_task is None:' in source
    assert '_cancel_io_tasks(pool_prodino_task, pump_group_task, keller_relay_task, rasen_relay_task)' in source
