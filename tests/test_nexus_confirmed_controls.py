from tools.nexus_confirmed_controls import CONTROLS, transform


def test_commands_are_explicit_state_is_not_a_toggle():
    original = {'type': 'entities', 'entities': list(CONTROLS), 'show_header_toggle': True}
    result, count = transform(original)
    assert count == 5
    assert original['show_header_toggle'] is True
    assert result['show_header_toggle'] is False
    assert result['entities'][0]['entity'] == 'sensor.nexus_command_status'
    for index, entity in enumerate(CONTROLS):
        state, buttons = result['entities'][1+index*2:3+index*2]
        assert state['type'] == 'simple-entity' and state['entity'] == entity
        assert state['tap_action']['action'] == 'none'
        for button, service in zip(buttons['entities'], ['switch.turn_on', 'switch.turn_off']):
            assert button['tap_action']['perform_action'] == service
            assert button['tap_action']['target']['entity_id'] == entity


def test_recursive_popups_and_unrelated_rows_preserved_and_idempotent():
    config = {'views': [{'cards': [{'tap_action': {'browser_mod': {'data': {'content': {
        'type': 'entities', 'entities': ['switch.nexus_control_enabled', 'switch.other']}}}}}]}]}
    result, count = transform(config)
    assert count == 1
    assert 'switch.other' in str(result)
    assert transform(result) == (result, 0)
