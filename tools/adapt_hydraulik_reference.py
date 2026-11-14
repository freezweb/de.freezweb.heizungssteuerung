"""Prepare a live SVG card from the approved drawing and current HA actions.

No device services are called. Deployment is deliberately a separate step.
"""
import argparse
import copy
import json
import xml.etree.ElementTree as ET
from pathlib import Path

NS = 'http://www.w3.org/2000/svg'
ET.register_namespace('', NS)


def adapt(source, previous):
    root = ET.fromstring(source)
    assert root.get('viewBox') == '0 0 2000 1250'
    root.find('{'+NS+'}desc').text = 'Korrigiertes Anlagenschema mit Livewerten und bestehenden HA-Bedienfenstern.'
    old = previous['elements']
    bindings, actions = [], []

    def at(x, y):
        matches = [n for n in root.iter('{'+NS+'}text')
                   if abs(float(n.get('x', '-999'))-x) < .01 and abs(float(n.get('y', '-999'))-y) < .01]
        assert len(matches) == 1, (x, y, len(matches))
        return matches[0]

    def text(ident, x, y, value, size=16, color='#ddf5fa', anchor='start'):
        n = ET.SubElement(root, '{'+NS+'}text', {'id':ident, 'x':str(x), 'y':str(y),
            'font-size':str(size), 'fill':color, 'font-family':'Arial, sans-serif', 'text-anchor':anchor})
        n.text = value
        return n

    def bind(node, entity, prefix='', unit=' \u00b0C', **extra):
        ident = node.get('id') or 'live-'+str(len(bindings))
        node.set('id', ident)
        node.text = prefix+'--'
        bindings.append(dict(id=ident, entity=entity, prefix=prefix, unit=unit, **extra))
        return ident

    def existing(x, y, index, prefix='', unit=' \u00b0C', **extra):
        assert old[index].get('entity'), index
        return bind(at(x,y), old[index]['entity'], prefix, unit, **extra)

    def action(ident, index, title=None):
        source_action = old[index]['tap_action']
        assert source_action['action'] == 'fire-dom-event'
        actions.append(dict(id=ident, title=title or source_action['browser_mod']['data']['title'], action=copy.deepcopy(source_action)))

    def region(ident, x,y,w,h,index,title=None):
        ET.SubElement(root,'{'+NS+'}rect',{'id':ident,'x':str(x),'y':str(y),'width':str(w),'height':str(h),
            'fill':'transparent'})
        action(ident,index,title)

    existing(100.5,276.08,29,'S ',maxWidth=75)
    existing(185,276.08,30,'VL ',maxWidth=78)
    existing(272,276.08,31,'RL ',maxWidth=78)
    existing(64,303,61,unit='',kind='text',maxWidth=245)
    power = existing(145,644.1,64,unit='',kind='text',maxWidth=245)
    action(power,64)
    for x,y,index,prefix in [(727.5,441.08,34,'Soll '),(850,441.08,35,'Pool '),
                            (707,606.08,40,'S '),(788.5,606.08,41,'VL '),(872.5,606.08,42,'RL ')]:
        existing(x,y,index,prefix,maxWidth=110 if index in [34,35] else 77)
    bind(at(678,469),old[37]['entity'],'VL ',maxWidth=120)
    bind(text('pool-return',810,469,''),old[38]['entity'],'RL ',maxWidth=120)
    for j,start in enumerate([46,51,56]):
        for k,prefix in enumerate(['VL Soll ','VL Ist ','RL Ist ']):
            existing(1855,214.6+j*165+k*34,start+k,prefix,maxWidth=174)
        for k,prefix in enumerate(['M Soll ','M Ist ']):
            x,y = (1423.5,312.58+j*165+k*28) if j<2 else (1807+k*102,650.24)
            existing(x,y,[44,49,54][j]+k,prefix if j<2 else ['M S ','M I '][k],' %',maxWidth=126 if j<2 else 90)
    for ident,x,y,index in [('C1',510,289,32),('C2',510,454,33),('B2',1025,453,39),('B3',1025,618,43)]:
        bind(text('value-mixer-'+ident,x,y,'',14,anchor='middle'),old[index]['entity'],unit=' %',maxWidth=75)
    existing(771.5,932.44,60,'Soll ',maxWidth=135)
    existing(934.5,931.76,59,'Speicher ',maxWidth=168)
    bind(at(1390,867.44),'sensor.heizung_keller_vorlauf_warmwasser','VL BW ',maxWidth=155)
    bind(at(1435,1033.44),'sensor.heizung_keller_ruecklauf_warmwasser','RL BW ',maxWidth=155)
    at(700,981).text='Trinkwasser: Vorlauf und Zirkulationsr\u00fccklauf'
    at(700,1007).text=''
    at(101,762).text='F\u00fcnf geregelte Pumpengruppen'
    at(1039,810).text=''
    at(25,1240).text='Anlagenschema nach korrigierter Vorlage \u00b7 Livewerte aus Home Assistant \u00b7 -- = nicht verf\u00fcgbar \u00b7 Pth: Sch\u00e4tzwert am SUNEX-Ausgang'

    cards = [('C1',50,197,275,118,0),('C2',50,362,275,118,1),('C3',50,527,275,82,2),
             ('B1',660,212,275,100,3),('B2',660,362,275,118,4),('B3',660,527,275,100,5)]
    cards += [(f'A{j+1}',1535,197+j*165,430,118,6+j) for j in range(3)]
    cards += [(f'D{j+1}',50,775+j*90,260,69,10+j) for j in range(5)]
    for ident,x,y,w,h,index in cards:
        region('hit-'+ident,x,y,w,h,index)
        action('mixer-'+ident,index)
    pump_indices = {'C1':15,'C3':16,'B1':17,'B2':18,'B3':19,'A1':20,'A2':21,'A3':22,
                    'D1':24,'D2':25,'D3':26,'D4':27,'D5':28}
    for ident,index in pump_indices.items():
        action('pump-'+ident,index, 'Umwaelzpumpe SUNEX - Ausgang DO23' if ident=='C1' else None)
        if old[index].get('entity'):
            bindings.append(dict(id='pump-'+ident,entity=old[index]['entity'],kind='state'))
    action('pump-C2',1)

    def popup(ident,title,entities):
        actions.append(dict(id=ident,title=title,action={'action':'fire-dom-event','browser_mod':{
            'service':'browser_mod.popup','data':{'title':title,'content':{'type':'entities',
            'show_header_toggle':False,'entities':entities}}}}))
    bw_entities = [
        'sensor.heizung_hauptsteuerung_brauchwasser_oben','number.heizung_hauptsteuerung_brauchwasser_soll_c',
        'switch.heizung_hauptsteuerung_freigabe_brauchwasser','binary_sensor.heizung_hauptsteuerung_brauchwasser_ladung_aktiv',
        'sensor.heizung_hauptsteuerung_brauchwasser_ladegrund','binary_sensor.heizung_hauptsteuerung_ausgang_pumpe_bw_lade',
        'binary_sensor.heizung_hauptsteuerung_hand_aktiv_ladepumpe_brauchwasser',
        'switch.heizung_hauptsteuerung_handwert_ladepumpe_brauchwasser','button.heizung_hauptsteuerung_auto_ladepumpe_brauchwasser']
    popup('pump-BW','Brauchwasser - Ladepumpe',bw_entities)
    popup('BW-storage','Brauchwasser - Speicher',bw_entities)
    bindings.append(dict(id='pump-BW',entity=old[23]['entity'],kind='state'))
    popup('pump-ZIRK','Warmwasserzirkulation',[
        'switch.umwalzpumpe_warmwasser','input_select.heizung_ww_zirkulation_modus',
        'sensor.heizung_keller_vorlauf_warmwasser','sensor.heizung_keller_ruecklauf_warmwasser'])
    bindings.append(dict(id='pump-ZIRK',entity='switch.umwalzpumpe_warmwasser',kind='state'))
    pressure = text('pressure-status',1655,1210,'',16)
    bind(pressure,'binary_sensor.heizung_hauptsteuerung_oelbrenner_wasserdruck_stoerung','Wasserdruck: ',unit='',labels={'on':'STOERUNG','off':'OK'})
    action('pressure-status',9,'Wasserdruckschutz Gesamtanlage')
    for ident,entity,value,x,color in [
        ('defrost-state','binary_sensor.nexus_defrost','Abtauung',64,'#68dcff'),
        ('fault-state','binary_sensor.sunex_stoerung','STOERUNG',210,'#ff6d6d')]:
        bind(text(ident,x,333,'',17,color),entity,unit='',labels={'on':value,'off':''},showWhen='on')
        actions.append(dict(id=ident,title=value,entity=entity,action={'action':'more-info'}))

    ids=[n.get('id') for n in root.iter() if n.get('id')]
    assert len(ids)==len(set(ids)), 'Duplicate SVG IDs'
    for item in bindings+actions: assert item['id'] in ids, item['id']
    assert len({b['id'] for b in bindings})==len(bindings)
    # Rendering only: never import active content from an uploaded drawing.
    for n in root.iter():
        assert n.tag.rsplit('}',1)[-1] not in ['script','foreignObject','image','use','a']
        assert not any(k.lower().startswith('on') or k.lower().endswith('href') for k in n.attrib)
    svg=ET.tostring(root,encoding='unicode')
    assert 'keine Live-Daten' not in svg and '17,6 kW' not in svg
    return dict(type='custom:heizung-hydraulik-card',svg=svg,bindings=bindings,actions=actions)


if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('svg',type=Path);parser.add_argument('dashboard',type=Path);parser.add_argument('output',type=Path)
    args=parser.parse_args()
    dashboard=json.loads(args.dashboard.read_text(encoding='utf-8'))
    card=dashboard['views'][0]['sections'][0]['cards'][0]['cards'][0]
    args.output.write_text(json.dumps(adapt(args.svg.read_text(encoding='utf-8'),card),indent=2,ensure_ascii=False),encoding='utf-8')
