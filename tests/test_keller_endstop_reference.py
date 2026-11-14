from unittest.mock import AsyncMock

import pytest

from heizung.lib.keller_relais import KellerRelayClient, KellerRelayConfig
from heizung.lib.state import StateStore
from test_keller_relais import _app_config


@pytest.fixture
def rig(tmp_path, monkeypatch):
    clock = [0.0]
    monkeypatch.setattr('heizung.lib.keller_relais.time.monotonic', lambda: clock[0])
    config = KellerRelayConfig.from_settings({'keller_relais': {
        'groups': {'fbh_eg': {'endstop_reference_enabled': True}},
        'command_delay_s': 0,
    }})
    client = KellerRelayClient(config, StateStore(tmp_path / 'state.json'))
    client._write_single_relay = AsyncMock()
    return client, clock


async def drive(client, target=100, manual=None):
    await client.write_outputs(_app_config(), {'K-DO01': True},
                               {'K-AO02': target}, manual)


@pytest.mark.asyncio
@pytest.mark.parametrize('position', [0, 99.1, 99.6, 100])
async def test_full_reference_even_if_estimate_already_at_endpoint(rig, position):
    client, clock = rig
    client.positions['fbh_eg'] = position
    await drive(client)
    assert client.snapshot()['fbh_eg']['referencing']
    assert client._last_relay_states[2] is True
    clock[0] = 119.9
    await drive(client)
    assert client._last_relay_states[2] is True
    clock[0] = 120
    await drive(client)
    assert client._last_relay_states[2] is False
    assert client.positions['fbh_eg'] == 100
    assert client.snapshot()['fbh_eg']['referenced_endpoint'] == 100
    clock[0] = 600
    await drive(client)
    assert not client.snapshot()['fbh_eg']['referencing']


@pytest.mark.asyncio
@pytest.mark.parametrize('target', [95, 97, 100])
async def test_opening_band_references_then_holds_without_closing(rig, target):
    client, clock = rig
    client.positions['fbh_eg'] = 99.1
    await drive(client, target)
    clock[0] = 120
    await drive(client, target)
    clock[0] = 130
    await drive(client, 95)
    assert client.positions['fbh_eg'] == 100
    assert client.snapshot()['fbh_eg']['direction'] == 'stopp'
    await drive(client, 94)
    assert client.snapshot()['fbh_eg']['direction'] == 'zu'


@pytest.mark.asyncio
async def test_target_change_aborts_and_does_not_claim_reference(rig):
    client, clock = rig
    await drive(client)
    clock[0] = 10
    await drive(client, 40)
    assert not client.snapshot()['fbh_eg']['referencing']
    assert client.snapshot()['fbh_eg']['referenced_endpoint'] == -1


@pytest.mark.asyncio
async def test_manual_stop_has_priority_and_invalidates_reference(rig):
    client, clock = rig
    await drive(client)
    clock[0] = 10
    await drive(client, manual={'r421_fbh_eg_fahrt': False})
    assert client._last_relay_states[2] is False
    assert not client.snapshot()['fbh_eg']['referencing']
    clock[0] = 20
    await drive(client)
    assert client.snapshot()['fbh_eg']['reference_remaining_s'] == 120


@pytest.mark.asyncio
async def test_manual_move_never_counts_as_automatic_reference(rig):
    client, clock = rig
    manual = {'r421_fbh_eg_fahrt': True, 'r421_fbh_eg_richtung': True}
    await drive(client, manual=manual)
    clock[0] = 150
    await drive(client, manual=manual)
    assert client.positions['fbh_eg'] == 100
    assert client.snapshot()['fbh_eg']['referenced_endpoint'] == -1


@pytest.mark.asyncio
async def test_restart_does_not_trust_persisted_reference(rig):
    client, clock = rig
    await drive(client)
    clock[0] = 120
    await drive(client)
    new = KellerRelayClient(client.config, client.state_store)
    new._write_single_relay = AsyncMock()
    await drive(new)
    assert new.positions['fbh_eg'] == 100
    assert new.snapshot()['fbh_eg']['referencing']


@pytest.mark.asyncio
async def test_references_again_after_leaving_open_band(rig):
    client, clock = rig
    await drive(client)
    clock[0] = 120
    await drive(client)
    await drive(client, 70)
    clock[0] = 140
    await drive(client, 100)
    assert client.snapshot()['fbh_eg']['reference_remaining_s'] == 120


@pytest.mark.asyncio
async def test_zero_uses_full_closing_reference(rig):
    client, clock = rig
    await drive(client, 0)
    assert client._last_relay_states[2] is True
    assert client._last_relay_states[3] is False
    clock[0] = 120
    await drive(client, 0)
    assert client._last_relay_states[2] is False
    assert client.snapshot()['fbh_eg']['referenced_endpoint'] == 0


@pytest.mark.asyncio
async def test_unchanged_target_refreshes_after_interval(rig):
    client, clock = rig
    await drive(client)
    clock[0] = 120
    await drive(client)
    clock[0] = 120 + 86400
    await drive(client)
    assert client.snapshot()['fbh_eg']['reference_remaining_s'] == 120


@pytest.mark.asyncio
async def test_runtime_change_invalidates_reference(rig):
    client, clock = rig
    await drive(client)
    clock[0] = 120
    await drive(client)
    assert client.set_runtime('fbh_eg', 140)
    await drive(client)
    assert client.snapshot()['fbh_eg']['reference_remaining_s'] == 140


@pytest.mark.asyncio
async def test_failure_invalidates_position_confidence_and_stops_counting(rig):
    client, clock = rig
    await drive(client)
    client._write_single_relay.side_effect = TimeoutError
    clock[0] = 120
    with pytest.raises(TimeoutError):
        await drive(client)
    assert client.snapshot()['fbh_eg']['referenced_endpoint'] == -1
    assert not client.snapshot()['fbh_eg']['moving']
    client._write_single_relay.side_effect = None
    clock[0] = 300
    await drive(client)
    assert client.snapshot()['fbh_eg']['reference_remaining_s'] == 120


@pytest.mark.asyncio
async def test_poll_mismatch_invalidates_reference(rig):
    client, clock = rig
    await drive(client)
    clock[0] = 120
    await drive(client)
    client._read_relay_states = AsyncMock(return_value={**client._last_desired_states, 2: True})
    await client.poll_status()
    assert client.snapshot()['fbh_eg']['referenced_endpoint'] == -1


@pytest.mark.asyncio
async def test_poll_failure_invalidates_reference(rig):
    client, clock = rig
    await drive(client)
    clock[0] = 120
    await drive(client)
    client._read_relay_states = AsyncMock(side_effect=TimeoutError)
    with pytest.raises(TimeoutError):
        await client.poll_status()
    assert client.snapshot()['fbh_eg']['referenced_endpoint'] == -1


@pytest.mark.asyncio
async def test_wrong_write_echo_is_not_accepted(rig):
    client, clock = rig
    client._request_rtu = AsyncMock(return_value=bytes.fromhex('01 06 00 03 01 00'))
    with pytest.raises(RuntimeError, match='Relaisbefehl'):
        await KellerRelayClient._write_single_relay(client, 2, True)


@pytest.mark.asyncio
async def test_shutdown_invalidates_motion(rig):
    client, clock = rig
    await drive(client)
    await client.all_off()
    clock[0] = 1000
    await drive(client)
    assert client.positions['fbh_eg'] == 0
    assert client.snapshot()['fbh_eg']['reference_remaining_s'] == 120


@pytest.mark.asyncio
async def test_direction_change_breaks_before_making(rig):
    client, clock = rig
    await drive(client, 0)
    client._write_single_relay.reset_mock()
    await drive(client, 100)
    calls = [(c.args[0], c.args[1]) for c in client._write_single_relay.call_args_list]
    assert calls.index((2, False)) < calls.index((3, True)) < calls.index((2, True))


@pytest.mark.asyncio
async def test_disabled_other_group_has_no_forced_reference(rig):
    client, clock = rig
    client.positions['hk_backup'] = 99.6
    await client.write_outputs(_app_config(), {}, {'K-AO04': 100})
    assert client._last_relay_states[5] is False
    assert not client.snapshot()['hk_backup']['referencing']


@pytest.mark.asyncio
async def test_slow_initial_writes_do_not_count_as_travel(rig):
    client, clock = rig
    async def slow_write(*args):
        clock[0] += 1
    client._write_single_relay.side_effect = slow_write
    await drive(client)
    started = clock[0]
    clock[0] = started + 119
    await drive(client)
    assert client.snapshot()['fbh_eg']['reference_remaining_s'] == 1
