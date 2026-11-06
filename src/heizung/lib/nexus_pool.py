"""Temporary floor-led cascade, removable after network hookup.

The native heat pump closes the fast temperature loop. This supervisor sets a
bounded inlet target and slowly limits excessive outlet temperature. It never
starts the compressor, drives a pump or sends oil-heating demand.
"""
from dataclasses import dataclass
import math
import json


def oil_circuit_idle(signals, connected, now):
    """Verified main-controller schema; pumpe_pool is DO19's heater loop."""
    try:
        return (connected and signals['heizung/status'][0]=='online'
            and 0 <= now-signals['heizung/heartbeat'][1] < 45
            and json.loads(signals['heizung/freigabe/state'][0])['senken']['pool'] is False
            and signals['heizung/do/pumpe_pool/state'][0]=='0'
            and signals['heizung/pool/heizung/aktiv'][0]=='0')
    except (KeyError,ValueError,TypeError):return False


LIMITS = {
    'target_c': (15, 40, 0.5, 38),
    'offset_c': (0, 2, 1, 0),
    'inlet_limit_c': (15, 50, 1, 40),
    'gain': (0.5, 5, 0.5, 2),
    'integral_time_s': (1800, 21600, 600, 7200),
    'water_limit_c': (35, 40, 0.5, 40),
    'outlet_limit_c': (35, 50, 1, 48),
    'interval_s': (300, 3600, 60, 600),
    'step_k': (1, 2, 1, 1),
    'write_budget_day': (2, 48, 1, 24),
}


def validate_setting(key, value):
    if key not in LIMITS or isinstance(value, bool) or not isinstance(value, (float, int)) or not math.isfinite(value):
        raise ValueError('Ungueltiger Reglerparameter')
    low, high, step, _ = LIMITS[key]
    steps=(value-low)/step
    if not low <= value <= high or not math.isclose(steps,round(steps),abs_tol=1e-8):
        raise ValueError(f'{key}: Bereich {low}..{high}, Schritt {step}')
    return int(value) if value==int(value) else float(value)


@dataclass(frozen=True)
class Decision:
    reason: str
    target: int | None = None
    suspend: bool = False


def decide(settings, live, *, oil_isolated, fresh, current, expected, now, last_write, writes_day,
           floor_c=None, floor_fresh=False, demand_c=None):
    if not settings.get('enabled', False):
        return Decision('Aus')
    if not fresh:
        return Decision('Messwerte fehlen - letzter Geraetesollwert bleibt bestehen')
    if not oil_isolated:
        return Decision('Gesperrt: Oel-Poolkreis nicht sicher getrennt')
    if live.get('faults') != ():
        return Decision('Gesperrt: Geraetefehler')
    if live.get('mode') != 'heating' or live.get('enabled') is not True:
        return Decision('Handeingriff oder Betriebsartwechsel', suspend=True)
    if type(current) is not int or not 15 <= current <= 50:
        return Decision('Gesperrt: ungueltiger Geraetesollwert')
    if expected is not None and current != expected:
        return Decision('Sollwert am Geraet geaendert - Handbetrieb', suspend=True)
    if live.get('defrost') or not live.get('flow_switch_closed') or not live.get('pump_running'):
        return Decision('Warten: Abtauung oder Stroemung/Pumpe nicht bestaetigt')
    inlet, outlet = live.get('water_inlet_temperature'), live.get('water_outlet_temperature')
    if any(isinstance(x, bool) or not isinstance(x, (int, float)) or not math.isfinite(x) for x in (inlet, outlet)):
        return Decision('Gesperrt: Temperatursensor ungueltig')
    if not 0 < inlet < 60 or not 0 < outlet < 65:
        return Decision('Gesperrt: Temperatur ausserhalb Plausibilitaet')
    # These software operating limits never replace native hardware protection.
    floor_valid=(floor_fresh and not isinstance(floor_c,bool) and isinstance(floor_c,(int,float))
                 and math.isfinite(floor_c) and 0<=floor_c<=45)
    protective=(inlet>=settings['water_limit_c'] or
                (floor_valid and floor_c>=settings['target_c']+0.5))
    if protective:
        if current==15:return Decision('Waermeanforderung aus: Boden-/Wassergrenze')
        if now-last_write<5:return Decision('Schreibpause: Boden-/Wassergrenze')
        if writes_day>=48:return Decision('Grenze erreicht, Schreibbudget erschoepft: Eingriff erforderlich')
        return Decision('Waermeanforderung zuruecknehmen: Boden-/Wassergrenze',15)
    if not floor_valid:
        return Decision('Gesperrt: Bodenfuehler fehlt oder ist veraltet')
    if demand_c is None:
        demand_c=settings['target_c']+settings['gain']*(settings['target_c']-floor_c)
    if not math.isfinite(demand_c):return Decision('Gesperrt: ungueltige Kaskadenanforderung')
    desired=int(math.floor(max(15,min(50,demand_c+settings['offset_c'],settings['inlet_limit_c']))+0.5))
    reason = 'Boden-PI aktiv'
    if outlet > settings['outlet_limit_c']:
        desired = max(15, min(desired, current - settings['step_k']))
        reason = 'Auslasstemperatur begrenzen'
    elif outlet >= settings['outlet_limit_c'] - 2 and desired > current:
        return Decision('Auslassgrenze - keine weitere Anhebung')
    if desired == current:
        return Decision(reason)
    if now-last_write < settings['interval_s']:
        return Decision('Schreibpause (EEPROM)')
    if writes_day >= settings['write_budget_day']:
        return Decision('Tages-Schreibbudget erreicht')
    requested = int(max(current-settings['step_k'], min(current+settings['step_k'], desired)))
    return Decision(reason, requested)
