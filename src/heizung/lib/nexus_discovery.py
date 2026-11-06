"""Home Assistant discovery for the single-owner NEXUS controller service."""
from sunex_nexus_protocol.catalog import CATALOG
from sunex_nexus_protocol.registers import MEASUREMENTS, MODES
from .nexus_pool import LIMITS

BASE = 'heizung/nexus'
DEVICE = {'identifiers':['heizung_nexus_m18'], 'name':'NEXUS M18', 'manufacturer':'SUNEX',
          'model':'M18 EVI', 'sw_version':'local-0.1.0'}
NAMES = {
 'water_inlet_temperature':'Wasser Einlass / Pool-Ruecklauf',
 'water_outlet_temperature':'Wasser Auslass', 'tank_temperature':'Tankfuehler',
 'ambient_temperature':'Aussentemperatur', 'return_gas_temperature':'Sauggastemperatur',
 'outdoor_coil_temperature':'Verdampfertemperatur', 'cooling_coil_temperature':'Kuehlwaermetauscher',
 'discharge_gas_temperature':'Heissgastemperatur', 'main_expansion_valve':'Hauptventil Rohwert',
 'auxiliary_expansion_valve':'Hilfsventil Rohwert', 'compressor_frequency':'Verdichterfrequenz',
 'dc_bus_voltage':'Zwischenkreisspannung', 'target_frequency':'Ziel-Verdichterfrequenz',
 'fan_1_speed':'Luefter 1 Drehzahl', 'dc_pump_speed_raw':'DC-Pumpe Rohwert',
 'target_c':'Pool Boden-Zieltemperatur', 'offset_c':'Pool Einlasskorrektur',
 'inlet_limit_c':'Waermepumpen-Sollmaximum', 'outlet_limit_c':'Pool Auslass-Betriebsgrenze',
 'gain':'Bodenregler Verstaerkung', 'integral_time_s':'Bodenregler Nachstellzeit',
 'water_limit_c':'Wasser Einlass-Betriebsgrenze',
 'interval_s':'Pool Schreib-Mindestabstand', 'step_k':'Pool Sollwertschritt',
 'write_budget_day':'Pool Schreibbudget je Tag'}


def entities():
    rows = []
    def add(component, key, name, path, **kwargs):
        payload = {'name':name,'unique_id':'heizung_nexus_'+key,
                   'default_entity_id':component+'.nexus_'+key,'device':DEVICE,
                   'state_topic':BASE+'/state','value_template':'{{ value_json'+path+' }}',
                   'availability_topic':BASE+'/availability', **kwargs}
        if component in ('sensor','binary_sensor'):
            payload['expire_after'] = 45
        rows.append((component,key,payload))
    for item in MEASUREMENTS:
        options = {}
        if item.unit:
            options['unit_of_measurement'] = '\u00b0C' if item.unit=='C' else item.unit
            options['state_class']='measurement'
            if item.unit=='C':options['device_class']='temperature'
        add('sensor',item.key,NAMES[item.key],".data['"+item.key+"']",**options)
    for key,name in [('enabled','Geraet freigegeben'),('compressor_running','Verdichter'),
                     ('fan_running','Luefter'),('pump_running','Wasserpumpe'),('defrost','Abtauung'),
                     ('flow_switch_closed','Stroemungskontakt geschlossen'),
                     ('evu_contact_closed','EVU-Kontakt geschlossen'),('sg_contact_closed','SG-Kontakt geschlossen')]:
        add('binary_sensor',key,name,".data['"+key+"']",payload_on='True',payload_off='False')
    add('sensor','faults','Fehlerstatus',".fault_text",icon='mdi:alert-circle-outline')
    add('sensor','last_command','Letzter Befehl',".last_command",icon='mdi:clipboard-check-outline')
    add('sensor','pool_reason','Pool Regelstatus',".pool.reason",icon='mdi:pool-thermometer')
    add('sensor','last_seen','Letzte Busantwort',".at",device_class='timestamp')
    add('sensor','writes_day','Schreibvorgaenge heute',".writes_day")
    add('binary_sensor','oil_isolated','Oel-Poolkreis Freigabe und Pumpe aus',".oil_isolated",payload_on='True',payload_off='False')
    add('sensor','pool_liner','Pool Bodenfuehler (Fuehrung)',".pool.liner",unit_of_measurement='\u00b0C',device_class='temperature',state_class='measurement')
    add('sensor','pool_demand','Bodenregler WP-Sollanforderung',".pool.demand_c",unit_of_measurement='\u00b0C',device_class='temperature',state_class='measurement')
    add('sensor','pool_integral','Bodenregler I-Anteil',".pool.integral_k",unit_of_measurement='K',state_class='measurement')
    for row in CATALOG:
        address=row['address']; key='r_'+row['hex'].lower()
        title=row['hex']+' '+row['name']
        path=".registers['"+str(address)+"']"
        if row['bounds']:
            lo,hi=row['bounds']
            add('number',key,title,path,min=lo,max=hi,step=1,mode='box',
                command_topic=BASE+'/command/'+key,retain=False,entity_category='config')
        else:
            add('sensor',key,title+' [Rohwert]',path,entity_category='diagnostic')
    for key,name in [('enabled','Freigabe'),('silent','Leisebetrieb'),('powerful','Leistungsbetrieb'),
                     ('weather_compensation','Heizkompensation'),('holiday','Urlaubsbetrieb')]:
        add('switch','control_'+key,name,".controls['"+key+"']",command_topic=BASE+'/command/control_'+key,
            payload_on='ON',payload_off='OFF',state_on='ON',state_off='OFF',retain=False)
    add('select','mode','Betriebsart',".data.mode",command_topic=BASE+'/command/mode',options=list(MODES.values()),retain=False)
    add('switch','pool_enabled','Provisorische Poolregelung',".pool.enabled",command_topic=BASE+'/command/pool_enabled',
        payload_on='ON',payload_off='OFF',state_on='ON',state_off='OFF',retain=False)
    add('switch','service_edit','Servicebearbeitung (10 Minuten)',".service_edit",command_topic=BASE+'/command/service_edit',
        payload_on='ON',payload_off='OFF',state_on='ON',state_off='OFF',retain=False,entity_category='config')
    for key,(lo,hi,step,default) in LIMITS.items():
        add('number','pool_'+key,NAMES[key],".pool.settings['"+key+"']",command_topic=BASE+'/command/pool_'+key,
            min=lo,max=hi,step=step,mode='box',retain=False)
    return rows
