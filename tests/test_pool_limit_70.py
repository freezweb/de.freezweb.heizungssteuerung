import pytest

from heizung.__main__ import _publish_temperature, _regler_number_definitions
from heizung.lib.pool_storage import PoolStorageController, compute_pool_storage
from heizung.lib.regler import ReglerParameter
from heizung.lib.state import StateStore


@pytest.mark.parametrize('value,expected', [(60, 60), (70, 70), (71, 70), (34, 35)])
def test_pool_limit_is_persisted_and_clamped(tmp_path, value, expected):
    store = StateStore(tmp_path / 'parameters.json')
    parameters = ReglerParameter.from_settings({}, store)
    assert parameters.set('pool_speicher_max_c', value)
    assert parameters.pool_speicher_max_c == expected
    assert ReglerParameter.from_settings({}, StateStore(store.path)).pool_speicher_max_c == expected


@pytest.mark.parametrize('maximum,expected', [(60, 60), (70, 70), (90, 70)])
def test_both_pool_controllers_honor_selected_limit(maximum, expected):
    values = dict(enabled=True, mode='Auto', actual_c=30, target_c=37,
                  maximum_c=maximum, gain=15, manual_target_c=55)
    assert compute_pool_storage(**values).storage_target_c == expected
    controller = PoolStorageController()
    assert controller.update(now_s=0, **values).storage_target_c == expected
    values['actual_c'] = 37.5
    assert controller.update(now_s=1, **values).allowed
    values['actual_c'] = 40.0
    assert not controller.update(now_s=2, **values).allowed
    values['actual_c'] = None
    assert not controller.update(now_s=2, **values).allowed


def test_discovery_limit_is_70_only_for_storage_maximum():
    definitions = {item['key']: item for item in _regler_number_definitions()}
    assert definitions['pool_speicher_max_c']['max'] == 70
    assert definitions['pool_heizung_vl_max_c']['max'] == 65


@pytest.mark.parametrize('value', [None, 335.7, -200, 850, float('nan'), float('inf')])
def test_bad_storage_display_values_are_unavailable_not_held(value):
    messages = []
    mqtt = type('Mqtt', (), {'publish': lambda self, *args, **kw: messages.append((args, kw))})()
    _publish_temperature(mqtt, 'heizung/temp/bw_oben/state', value, valid_range_c=(-20, 95))
    assert messages == [
        (('heizung/temp/bw_oben/availability', 'offline'), {'retain': True}),
        (('heizung/temp/bw_oben/state', ''), {'retain': True}),
    ]


@pytest.mark.parametrize('value', [-20, 44.2, 70, 95])
def test_valid_storage_display_values_remain_visible(value):
    messages = []
    mqtt = type('Mqtt', (), {'publish': lambda self, *args, **kw: messages.append((args, kw))})()
    _publish_temperature(mqtt, 'heizung/temp/bw_oben/state', value, valid_range_c=(-20, 95))
    assert messages[-1][0] == ('heizung/temp/bw_oben/state', f'{value:.1f}')


@pytest.mark.parametrize('limit', [60, 70])
def test_storage_request_and_reserve_leave_sensor_shutdown_intact(limit):
    from test_oelbrenner_safety import _io_map, _TestConfig
    from heizung.__main__ import _compute_auto_outputs
    from heizung.lib.iohw import HardwareSnapshot
    from heizung.lib.failsafe import FailsafeState
    from heizung.lib.freigaben import Freigaben

    config = _TestConfig(_io_map(), {'brauchwasser': {'kessel_reserve_k': 15}})
    parameters = ReglerParameter(brauchwasser_soll_c=55, brauchwasser_hysterese_k=1)
    mqtt = type('Mqtt', (), {'demands': {}, 'pv': {}})()
    permissions = Freigaben(sources={'oelbrenner': True}, sinks={'brauchwasser': True})
    control = PoolStorageController().update(now_s=0, enabled=True, mode='Auto',
        actual_c=30, target_c=37, maximum_c=limit, gain=15, manual_target_c=55)
    for actual in (44, 335.7):
        routing, storage, *_ = _compute_auto_outputs(
            config, mqtt, HardwareSnapshot(rtd={'RTD01': 40, 'RTD03': actual}),
            FailsafeState(False, (), None), permissions, parameters,
            False, False, 0, False, False, pool_storage_state=control)
        if actual == 44:
            assert storage.active
            assert storage.soll_c == limit
            assert routing.vl_soll == limit + 15
        else:
            assert not storage.active
            assert storage.reason == 'sensor_bw_oben_ungueltig'
    assert parameters.brauchwasser_soll_c == 55
