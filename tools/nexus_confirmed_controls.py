"""Idempotent Lovelace transform: confirmed state plus explicit native commands."""
from copy import deepcopy

CONTROLS = {
    'switch.nexus_control_enabled': 'Freigabe',
    'switch.nexus_control_silent': 'Leisebetrieb',
    'switch.nexus_control_powerful': 'Leistungsbetrieb',
    'switch.nexus_control_weather_compensation': 'Witterungsfuehrung',
    'switch.nexus_control_holiday': 'Urlaubsbetrieb',
}


def transform(config):
    result = deepcopy(config)
    count = 0

    def visit(node):
        nonlocal count
        if isinstance(node, list):
            for child in node:
                visit(child)
        elif isinstance(node, dict):
            if node.get('type') == 'entities':
                rows = []
                changed = False
                for row in node.get('entities', []):
                    entity = row if isinstance(row, str) else row.get('entity')
                    if entity in CONTROLS and (isinstance(row, str) or not row.get('type')):
                        changed = True
                        count += 1
                        rows.append({'type': 'simple-entity', 'entity': entity,
                                     'name': CONTROLS[entity], 'tap_action': {'action': 'none'}})
                        rows.append({'type': 'buttons', 'entities': [
                            {'entity': entity, 'name': label, 'show_name': True,
                             'icon': icon, 'tap_action': {
                                 'action': 'perform-action', 'perform_action': service,
                                 'target': {'entity_id': entity}},
                             'hold_action': {'action': 'none'},
                             'double_tap_action': {'action': 'none'}}
                            for label, icon, service in [
                                ('Ein', 'mdi:power', 'switch.turn_on'),
                                ('Aus', 'mdi:power-off', 'switch.turn_off')]]})
                    else:
                        rows.append(row)
                if changed:
                    rows.insert(0, {'entity': 'sensor.nexus_command_status', 'name': 'Befehlsstatus'})
                    node['entities'] = rows
                    node['show_header_toggle'] = False
            for child in node.values():
                visit(child)

    visit(result)
    return result, count
