"""Exercise the production output-publication block without running hardware IO."""
import ast
import inspect
from types import SimpleNamespace

import pytest
import heizung.__main__ as main


def publish_outputs(applied, feedback, hand):
    tree = ast.parse(inspect.getsource(main._publish_state))
    body = tree.body[0].body
    start = next(i for i, node in enumerate(body) if isinstance(node, ast.Assign)
                 and any(isinstance(t, ast.Name) and t.id == 'hand_snapshot' for t in node.targets))
    stop = next(i for i in range(start, len(body)) if isinstance(body[i], ast.For)
                and ast.unparse(body[i].iter) == 'app_config.io_map.ao.items()')
    block = ast.Module(body=body[start:stop], type_ignores=[])
    messages = []
    mqtt = SimpleNamespace(base='heizung', publish=lambda topic, value, **kw: messages.append((topic, value, kw)))
    io_map = SimpleNamespace(do={
        'R1': SimpleNamespace(komponente='r421b16_relais_1_fbh_eg_pumpe'),
        'R4': SimpleNamespace(komponente='r421b16_relais_4_hk_backup_pumpe'),
        'BW': SimpleNamespace(komponente='pumpe_bw_lade')})
    scope = dict(mqtt=mqtt, base=mqtt.base, app_config=SimpleNamespace(io_map=io_map),
                 applied_do=applied, keller_relay_states=feedback,
                 hand_auto=SimpleNamespace(snapshot=lambda: hand),
                 _publish_keller_relay_states=main._publish_keller_relay_states)
    exec(compile(block, '<production-output-publication>', 'exec'), scope)
    return messages


@pytest.mark.parametrize('on', [True, False])
@pytest.mark.parametrize('manual', [True, False])
def test_relay_feedback_published_once_without_false_pulse(on, manual):
    feedback = {'r421b16_relais_1_fbh_eg_pumpe': on, 'r421b16_relais_4_hk_backup_pumpe': on}
    messages = publish_outputs({'BW': True, 'R1': not on}, feedback,
                               {'R1': {'hand': manual, 'wert': True}})
    for component in feedback:
        assert [(v, kw) for t, v, kw in messages if t == f'heizung/do/{component}/state'] == [
            ('1' if on else '0', {'retain': True})]
    assert ('heizung/do/pumpe_bw_lade/state', '1', {'retain': True}) in messages
    assert ('heizung/r421b16_relais_1_fbh_eg_pumpe/hand/mode/state',
            '1' if manual else '0', {'retain': True}) in messages


@pytest.mark.parametrize('feedback', [None, {}])
def test_without_relay_feedback_other_output_publication_is_unchanged(feedback):
    messages = publish_outputs({'R1': True, 'BW': False}, feedback, {})
    assert [v for t, v, _ in messages if t == 'heizung/do/r421b16_relais_1_fbh_eg_pumpe/state'] == ['1']
    assert [v for t, v, _ in messages if t == 'heizung/do/pumpe_bw_lade/state'] == ['0']
