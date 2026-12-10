"""Pool two-way valve on DO12/13; DO02 remains the charging pump.

Position is a time estimate, never a shaft/flow feedback. Relay feedback is
the process image only. An unknown position is homed closed with the pump off.
"""
from __future__ import annotations

import math
import logging

log = logging.getLogger(__name__)


class PoolValveController:
    def __init__(self, runtime_s: float = 120.0):
        self.runtime_s = max(30.0, min(600.0, float(runtime_s)))
        self.position = None
        self.target = 0.0
        self.last_now = None
        self.last_command = 'stop'
        self.last_direction = 'stop'
        self.stopped_since = None
        self.reference_s = 0.0
        self.reference_started = None
        self.next_control = 0.0
        self.fault = None
        self.motion_since = None
        self.last_reason = None

    def update(self, *, now: float, requested: bool, permitted: bool,
               outlet_c: float | None, target_c: float | None,
               feedback_open: bool | None, feedback_close: bool | None,
               manual_target: float | None = None) -> dict:
        dt = 0.0 if self.last_now is None else now - self.last_now
        self.last_now = now
        if dt < 0 or dt > 10:
            self.position = None
            self.reference_s = 0.0
            self.reference_started = None
            self.last_command = 'stop'
            self.stopped_since = now
            return self._result('stop', False, 'zyklusluecke_referenz_noetig')
        actual = ('open' if feedback_open else 'close' if feedback_close else 'stop')
        if feedback_open and feedback_close:
            self.fault = 'beide_richtungen_aktiv'
        if feedback_open is None or feedback_close is None:
            self.fault = 'ausgangsrueckmeldung_fehlt'
        if self.fault:
            self.position = None
            return self._result('stop', False, self.fault)
        if self.last_command != 'stop' and self.motion_since is not None and now-self.motion_since > self.runtime_s+30:
            self.fault = 'fahrt_timeout'
            self.position = None
            return self._result('stop', False, self.fault)

        if actual == self.last_command:
            if self.position is not None:
                change = dt * 100.0 / self.runtime_s
                self.position = max(0.0, min(100.0, self.position + (change if actual == 'open' else -change if actual == 'close' else 0)))
            if actual == 'close' and self.position is None:
                self.reference_s += dt
        elif actual != 'stop':
            self.fault = 'unerwartete_richtung'
            self.position = None
            return self._result('stop', False, self.fault)

        if self.position is None:
            self.target = 0.0
            if self.reference_started is None:
                self.reference_started = now
            if self.reference_s >= self.runtime_s + 10:
                self.position = 0.0
                self.next_control = now
                return self._result('stop', False, 'referenz_geschlossen')
            if now - self.reference_started > self.runtime_s + 40:
                self.fault = 'referenz_timeout'
                return self._result('stop', False, self.fault)
            return self._drive('close', False, 'referenzfahrt_zu', now, actual)

        valid = all(v is not None and math.isfinite(v) for v in (outlet_c, target_c))
        valid = valid and 0 <= outlet_c <= 90 and 5 <= target_c <= 70
        reason = 'regeln'
        if not permitted:
            self.target = 0.0
            reason = 'schutzsperre'
        elif not valid:
            self.target = 0.0
            reason = 'sensor_ungueltig'
        elif outlet_c >= target_c + 2:
            self.target = 0.0
            reason = 'wt_temperaturgrenze'
        elif not requested:
            self.target = 0.0
            reason = 'keine_anforderung'
        elif manual_target is not None:
            if not math.isfinite(manual_target):
                self.target = 0.0
                reason = 'handwert_ungueltig'
            else:
                self.target = max(0.0, min(100.0, manual_target))
                reason = 'handstellung'
        elif now >= self.next_control:
            error = target_c - outlet_c
            # Slow bounded increments suit a nonlinear ball valve. Do not wind
            # up while a previous move is still in progress.
            if abs(error) > .4:
                self.target = max(0.0, min(100.0, self.position + max(-10.0, min(5.0, error * 2.0))))
            self.next_control = now + 20.0
        if reason != 'regeln':
            self.next_control = now
        direction = 'open' if self.target - self.position > .8 else 'close' if self.position - self.target > .8 else 'stop'
        # No pump against a shut valve, also when a manual pump request exists.
        pump = bool(permitted and valid and requested and self.target >= 5 and self.position >= 5 and reason not in {'wt_temperaturgrenze','handwert_ungueltig'})
        return self._drive(direction, pump, reason, now, actual)

    def _drive(self, direction, pump, reason, now, actual):
        if direction != 'stop' and self.last_direction not in ('stop', direction):
            if actual != 'stop' or self.stopped_since is None or now-self.stopped_since < 1.0:
                direction = 'stop'
                reason = 'richtungswechsel_pause'
        if direction == 'stop':
            if actual != 'stop' or self.stopped_since is None:
                self.stopped_since = now
        else:
            self.last_direction = direction
            self.stopped_since = None
        if direction == 'stop':
            self.motion_since = None
        elif self.last_command != direction or self.motion_since is None:
            self.motion_since = now
        return self._result(direction, pump, reason)

    def _result(self, direction, pump, reason):
        if reason != self.last_reason:
            log.info('Poolventil: grund=%s pumpe=%s richtung=%s position=%s ziel=%.1f',
                     reason, pump, direction, self.position, self.target)
            self.last_reason = reason
        self.last_command = direction
        return {'open': direction == 'open', 'close': direction == 'close',
                'pump': pump, 'position_pct': None if self.position is None else round(self.position, 1),
                'target_pct': round(self.target, 1), 'position_estimated': True,
                'referenced': self.position is not None, 'reason': reason,
                'fault': self.fault, 'runtime_s': self.runtime_s,
                'reference_remaining_s': max(0.0, self.runtime_s+10-self.reference_s) if self.position is None else 0.0}


def publish_discovery(mqtt, prefix, device, publish):
    topic = f'{mqtt.base}/pool/ventil/state'
    for key, label, field, unit in [
        ('stellung_geschaetzt', 'Pool Ventil Stellung geschaetzt', 'position_pct', '%'),
        ('soll', 'Pool Ventil Soll', 'target_pct', '%'),
        ('grund', 'Pool Ventil Regelgrund', 'reason', None),
        ('referenz_rest', 'Pool Ventil Referenz Restzeit', 'reference_remaining_s', 's')]:
        payload = {'name':label, 'state_topic':topic, 'value_template':'{{ value_json.'+field+' }}',
                   'json_attributes_topic':topic, 'expire_after':30, 'device':device}
        if unit:
            payload.update(unit_of_measurement=unit)
        if field == 'position_pct':
            payload['availability'] = [{'topic':f'{mqtt.base}/status'},
                {'topic':topic,'value_template':"{{ 'online' if value_json.referenced else 'offline' }}"}]
            payload['availability_mode'] = 'all'
        publish(mqtt,prefix,'sensor','pool_ventil_'+key,payload)
    publish(mqtt,prefix,'binary_sensor','pool_ventil_stoerung',{
        'name':'Pool Ventil Stoerung','state_topic':topic,'device_class':'problem',
        'value_template':"{{ 'ON' if value_json.fault else 'OFF' }}",'expire_after':30,
        'json_attributes_topic':topic,'device':device})
