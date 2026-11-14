import ast
import asyncio
import inspect
from unittest.mock import AsyncMock

import pytest

import heizung.__main__ as main
from heizung.lib.rasen_bewaesserung import RasenBewaesserungConfig, RasenBewaesserungController, Stm8RelayBoardConfig
from heizung.lib.state import StateStore


@pytest.mark.asyncio
async def test_slow_status_poll_does_not_stop_pressure_ticks():
    entered, release = asyncio.Event(), asyncio.Event()
    controller = AsyncMock()

    async def poll():
        entered.set()
        await release.wait()

    controller.poll_status.side_effect = poll
    job = asyncio.create_task(main._exchange_rasen_relays(controller, False, 100, read_status=True))
    try:
        await asyncio.wait_for(entered.wait(), 1)
        for _ in range(10):
            await asyncio.sleep(0.005)
            assert not job.done()
        controller.write_applied.assert_awaited_once_with(False)
        release.set()
        await asyncio.wait_for(job, 1)
    finally:
        await main._cancel_io_tasks(job)


@pytest.mark.asyncio
async def test_stop_during_poll_is_state_only_and_next_job_is_last_writer(tmp_path):
    entered, release = asyncio.Event(), asyncio.Event()
    writes = []

    class Client:
        async def write_relay(self, relay, on, **kwargs):
            if kwargs.get('expect_response'):
                entered.set()
                await release.wait()
            writes.append((relay, on))

    config = RasenBewaesserungConfig(enabled=True, comm_blink_enabled=False,
        relay_board=Stm8RelayBoardConfig(host='127.0.0.1', status_read_enabled=False))
    controller = RasenBewaesserungController(config, Client(), StateStore(tmp_path / 'rasen.json'))
    await controller.start(100, reason='test', apply_output=False)
    assert not writes and controller.snapshot(100).active
    job = asyncio.create_task(main._exchange_rasen_relays(controller, True, 100, read_status=True))
    try:
        await asyncio.wait_for(entered.wait(), 1)
        before_stop = list(writes)
        await asyncio.wait_for(controller.stop(101, apply_output=False), 0.1)
        assert writes == before_stop
        assert not controller.snapshot(101).active
        release.set()
        await asyncio.wait_for(job, 1)
        await main._exchange_rasen_relays(controller, False, 102, read_status=True)
        assert [on for relay, on in writes if relay == config.relay] == [True, True, False, False]
        assert not controller.snapshot(102).active
    finally:
        await main._cancel_io_tasks(job)


@pytest.mark.asyncio
async def test_failed_write_does_not_continue_with_old_state_echo():
    controller = AsyncMock()
    controller.write_applied.side_effect = TimeoutError('offline')
    with pytest.raises(TimeoutError):
        await main._exchange_rasen_relays(controller, False, 100, read_status=True)
    controller.poll_status.assert_not_awaited()
    controller.update_comm_blink.assert_not_awaited()


def test_production_has_one_io_owner_and_commands_defer_writes():
    source = inspect.getsource(main.run)
    tree = ast.parse(source)
    for n in ast.walk(tree):
        if isinstance(n, ast.Await) and isinstance(n.value, ast.Call):
            f = n.value.func
            assert not (isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name)
                        and f.value.id == 'rasen_bewaesserung_controller'
                        and f.attr in {'write_applied', 'poll_status', 'update_comm_blink'})
    assert 'if rasen_relay_task is None:' in source
    assert '_cancel_io_tasks(pool_prodino_task, pump_group_task, keller_relay_task, rasen_relay_task)' in source
    commands = ast.parse(inspect.getsource(main._handle_mqtt_commands))
    found = 0
    for n in ast.walk(commands):
        if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute) and isinstance(n.func.value, ast.Name):
            if n.func.value.id == 'rasen_bewaesserung_controller' and n.func.attr in {'start', 'stop'}:
                assert any(k.arg == 'apply_output' and isinstance(k.value, ast.Constant) and k.value.value is False for k in n.keywords)
                found += 1
    assert found == 2
