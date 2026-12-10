"""House priority over Pool comfort heat; never bypass actuator safety gates."""
from dataclasses import replace
import math

from .plant_observer import ROOMS, ROOM_WINDOWS


def _valid(value, low, high):
    return (not isinstance(value, bool) and isinstance(value, (int, float))
            and math.isfinite(value) and low <= value <= high)


class HousePriorityController:
    def __init__(self, enter_s=120.0, recover_s=60.0, frost_hold_s=180.0):
        self.enter_s = max(0.0, float(enter_s))
        self.recover_s = max(0.0, float(recover_s))
        self.frost_hold_s = max(180.0, float(frost_hold_s))
        self.reset()

    def reset(self):
        self.blocked = True
        self.shortage_since = None
        self.recovered_since = None
        self.frost = False
        self.warm_since = None
        self.last_now = None

    def update(self, *, enabled, telemetry, connected, demands, releases,
               local, pool_c, outlet_c, now, monotonic):
        if self.last_now is not None and not 0 <= monotonic-self.last_now <= 30:
            self.reset()
        self.last_now = monotonic
        if not enabled:
            self.reset()
            return {'enabled':False, 'comfort_allowed':True, 'frost_active':False,
                    'frost_sensor_fault':False, 'reason':'nicht_eingerichtet',
                    'recovery_remaining_s':0, 'at':now}

        fresh = (connected and telemetry is not None
                 and 0 <= now-telemetry.received_at <= 90
                 and -15 <= now-telemetry.sent_at <= 90)
        missing, rooms, shortages = [], {}, []
        circuits, room_deficits = {}, []
        recovered = True
        for circuit, prefix in [('fbh_eg','eg_'), ('hk_backup','og_')]:
            demand = demands.get(circuit)
            if not releases.sink_enabled(circuit) or not demand or not demand.aktiv:
                continue
            requesting = False
            for room in (r for r in ROOMS if r.startswith(prefix)):
                window_key = ROOM_WINDOWS.get(room)
                if window_key:
                    window_open = telemetry.value(window_key, now) if fresh else None
                    if window_open not in (0, 1):
                        missing.append(window_key)
                        continue
                    if window_open == 1:
                        rooms[room] = {'ignored': 'fenster_offen', 'window_open': True}
                        continue
                temp = telemetry.value(room+'_temperatur', now) if fresh else None
                target = telemetry.value(room+'_soll', now) if fresh else None
                key = room+('_regler_pct' if prefix=='eg_' else '_ventil_1')
                command = telemetry.value(key, now) if fresh else None
                if temp is None or target is None or command is None:
                    missing.append(room)
                    continue
                error = target-temp
                rooms[room] = {'error_k':round(error,3), 'request_pct':command}
                # Explicit setbacks and a disabled/non-demanding room do not
                # starve Pool comfort. Circuit demand/release remain authoritative.
                wants_heat = target > 10 and command > 0
                requesting |= wants_heat and command >= 10
                if wants_heat and error > .5:
                    room_deficits.append(room+'_untertemperatur')
            circuits[circuit] = {'requesting': requesting}
            if requesting:
                actual = local.get(circuit+'_vl')
                target = demand.vl_soll
                if not _valid(actual, 0, 90) or not _valid(target, 5, 70):
                    missing.append(circuit+'_vorlauf')
                else:
                    delta = target-actual
                    circuits[circuit].update(actual_c=actual, target_c=target,
                                             deficit_k=round(delta,3))
                    if delta > 3:
                        shortages.append(circuit+'_vorlaufdefizit')
                    if delta > 1:
                        recovered = False

        if not fresh or missing:
            self.blocked = True
            self.shortage_since = self.recovered_since = None
            reason = 'hausdaten_fehlen'
        elif shortages:
            self.recovered_since = None
            if self.shortage_since is None:
                self.shortage_since = monotonic
            if monotonic-self.shortage_since >= self.enter_s:
                self.blocked = True
            reason = 'hausvorrang' if self.blocked else 'hausbedarf_bestaetigung'
        elif self.blocked:
            self.shortage_since = None
            if recovered:
                if self.recovered_since is None:
                    self.recovered_since = monotonic
                if monotonic-self.recovered_since >= self.recover_s:
                    self.blocked = False
            else:
                self.recovered_since = None
            reason = 'haus_erholung' if self.blocked else 'pool_freigegeben'
        else:
            self.shortage_since = self.recovered_since = None
            reason = 'pool_freigegeben'

        frost_valid = _valid(pool_c, 0, 45) and _valid(outlet_c, 0, 90)
        if not frost_valid:
            # Invalid sensors must not bypass the existing Pool sensor lock.
            self.frost = False
            self.warm_since = None
        elif min(pool_c, outlet_c) <= 7:
            self.frost = True
            self.warm_since = None
        elif self.frost:
            if min(pool_c, outlet_c) >= 10:
                if self.warm_since is None:
                    self.warm_since = monotonic
                if monotonic-self.warm_since >= self.frost_hold_s:
                    self.frost = False
                    self.warm_since = None
            else:
                self.warm_since = None

        remaining = (max(0.0, self.recover_s-(monotonic-self.recovered_since))
                     if self.blocked and self.recovered_since is not None else self.recover_s if self.blocked else 0.0)
        return {'enabled':True, 'comfort_allowed':not self.blocked,
                'frost_active':self.frost, 'frost_sensor_fault':not frost_valid,
                'reason':reason, 'shortages':shortages, 'missing':missing,
                'rooms':rooms, 'room_deficits':room_deficits, 'circuits':circuits,
                'priority_basis':'heizkreis_vorlauf',
                'recovery_remaining_s':round(remaining,1),
                'frost_warm_remaining_s':(round(max(0,self.frost_hold_s-(monotonic-self.warm_since)),1)
                                          if self.warm_since is not None else self.frost_hold_s if self.frost else 0),
                'pool_c':pool_c, 'outlet_c':outlet_c, 'at':now}


def apply_pool_priority(storage, heating, decision, *, frost_permitted=False):
    """Gate both legacy Pool demand paths without changing persisted setpoints."""
    if storage.mode == 'Frostschutz':
        heating = replace(heating, active=False, vl_soll_c=None, reason='frostschutz_nur_speicher')
        allowed = False
        if not storage.enabled or not decision['enabled'] or not frost_permitted:
            reason = 'frostschutz_gesperrt'
        elif decision['frost_sensor_fault']:
            reason = 'frostmesswert_fehlt'
        elif not decision['frost_active']:
            reason = 'frostschutz_wartet'
        else:
            reason = 'frostschutz_aktiv'
            allowed = True
        return replace(storage, allowed=allowed, storage_target_c=15.0 if allowed else None,
                       reason=reason, control='frostschutz', integral_k=0.0), heating
    if storage.enabled and storage.mode == 'Aus':
        return storage, replace(heating, active=False, vl_soll_c=None, reason='aus')
    if not decision['enabled'] or decision['comfort_allowed']:
        return storage, heating
    heating = replace(heating, active=False, vl_soll_c=None, reason=decision['reason'])
    if not storage.enabled or storage.mode != 'Auto':
        return storage, heating
    allowed = decision['frost_active'] and not decision['frost_sensor_fault']
    return replace(storage, allowed=allowed, storage_target_c=15.0 if allowed else None,
                   reason=('hausvorrang_frostschutz' if allowed else
                           'frostmesswert_fehlt' if decision['frost_sensor_fault'] else decision['reason']),
                   control='hausvorrang', integral_k=0.0), heating


def publish_discovery(mqtt, prefix, device, publish):
    topic = f'{mqtt.base}/pool/hausvorrang/state'
    for key, title, field, unit in [
        ('grund','Pool Hausvorrang Grund','reason',None),
        ('erholung_rest','Pool Hausvorrang Erholung Restzeit','recovery_remaining_s','s')]:
        payload = {'name':title, 'state_topic':topic, 'json_attributes_topic':topic,
                   'value_template':'{{ value_json.'+field+' }}', 'expire_after':30, 'device':device}
        if unit:
            payload['unit_of_measurement'] = unit
        publish(mqtt,prefix,'sensor','pool_hausvorrang_'+key,payload)
    for key, title, expression in [
        ('aktiv','Pool Hausvorrang Aktiv','value_json.enabled and not value_json.comfort_allowed'),
        ('frostschutz','Pool Frostschutz Aktiv','value_json.frost_active'),
        ('sensorfehler','Pool Frostschutz Sensorfehler','value_json.frost_sensor_fault')]:
        payload={'name':title,'state_topic':topic,'expire_after':30,'device':device,
                 'value_template':"{{ 'ON' if "+expression+" else 'OFF' }}"}
        if key=='sensorfehler':
            payload['device_class']='problem'
        publish(mqtt,prefix,'binary_sensor','pool_hausvorrang_'+key,payload)
