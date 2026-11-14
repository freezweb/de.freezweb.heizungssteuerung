"""Add display-only SUNEX thermal-power data to an existing HA dashboard."""
from copy import deepcopy

POWER = 'sensor.sunex_waermeleistung_geschaetzt'
DISPLAY = 'sensor.sunex_waermeleistung_anzeige'
STATUS = 'sensor.sunex_waermeleistung_status'
DELTA = 'sensor.sunex_spreizung'
FLOW = 'input_number.sunex_volumenstrom_annahme'


def power_card():
    return {'type': 'entities', 'title': 'SUNEX Waermeleistung',
            'show_header_toggle': False, 'entities': [
                {'entity': POWER, 'name': 'Leistung (ca.)'},
                {'entity': STATUS, 'name': 'Datenqualitaet'},
                {'entity': DELTA, 'name': 'Spreizung'},
                {'entity': FLOW, 'name': 'Q (angenommen)'},
                {'type': 'section', 'label': 'Q: Volumenstrom; 0: unbekannt'},
                {'type': 'section', 'label': 'SUNEX-Ausgang, vor Leitungsverlusten'},
            ]}


def transform(dashboard):
    result = deepcopy(dashboard)

    def walk(node):
        if isinstance(node, list):
            for child in list(node):
                walk(child)
        elif isinstance(node, dict):
            for child in list(node.values()):
                walk(child)
            if node.get('title') == 'SUNEX NEXUS M18':
                content = node.get('content', {})
                cards = content.get('cards', [])
                if content.get('type') == 'vertical-stack' and not any(c.get('title') == power_card()['title'] for c in cards):
                    cards.insert(0, power_card())
            if node.get('type') == 'picture-elements' and any(e.get('entity') == 'sensor.nexus_water_outlet_temperature' for e in node.get('elements', [])):
                if not any(e.get('entity') == DISPLAY for e in node['elements']):
                    node['elements'].append({
                        'type': 'state-label', 'entity': DISPLAY,
                        'style': {'left': '16%', 'top': '50%', 'font-size': '10px',
                                  'color': '#ffffff', 'background': '#24353e', 'padding': '4px 6px'},
                        'tap_action': {'action': 'fire-dom-event', 'browser_mod': {
                            'service': 'browser_mod.popup', 'data': {
                                'title': 'SUNEX Waermeleistung', 'content': power_card()}}}})
    walk(result)
    nexus = next((v for v in result['views'] if v.get('path') == 'nexus'), None)
    if nexus:
        cards = nexus.get('cards')
        if cards is None and nexus.get('sections'):
            cards = nexus['sections'][0].get('cards')
        if cards is not None and not any(c.get('title') == power_card()['title'] for c in cards):
            cards.insert(0, power_card())
    return result
