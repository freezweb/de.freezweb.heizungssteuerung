"""External SUNEX circulation with conservative loss-of-telemetry behavior."""
from datetime import datetime
import math


def finite(value):
    return type(value) in (int, float) and math.isfinite(value)


class SunexCirculation:
    def __init__(self):
        self.on = False
        self.on_since = 0.0
        self.hold_until = 0.0
        self.valid_since = None
        self.cold = True
        self.warm_since = None
        self.last_update = None

    def update(self, packet, *, online, connected, request, now, monotonic):
        data = {}
        valid = False
        inlet = outlet = None
        # A controller pause is not evidence of continuously warm water.
        if self.last_update is not None and not 0 <= monotonic-self.last_update <= 30:
            self.cold = True
            self.warm_since = None
            self.valid_since = None
        self.last_update = monotonic
        try:
            payload, received = packet
            measured = datetime.fromisoformat(payload['at'])
            if measured.tzinfo is None:
                raise ValueError('Source timestamp must have a timezone')
            stamp = measured.timestamp()
            data = payload['data']
            inlet, outlet = (data[key] for key in ('water_inlet_temperature', 'water_outlet_temperature'))
            valid = (online is True and connected and 0 <= now-received <= 30
                     and -5 <= now-stamp <= 30
                     and all(finite(t) and -40 <= t <= 110 for t in (inlet, outlet))
                     and all(type(data.get(key)) is bool for key in
                             ('enabled', 'compressor_running', 'defrost', 'pump_running')))
        except (TypeError, ValueError, KeyError, OverflowError, AttributeError):
            pass
        starting = False
        if isinstance(request, dict):
            sent, until = request.get('at'), request.get('until')
            starting = (finite(sent) and finite(until) and -5 <= now-sent <= 45
                        and sent < until <= sent+45 and now <= until)
        if not valid:
            self.valid_since = None
            self.cold = True
            self.warm_since = None
            wanted, reason = True, 'Temperatur/Kommunikation fehlt'
        else:
            if self.valid_since is None:
                self.valid_since = monotonic
            if min(inlet, outlet) <= 10:
                self.cold = True
            if self.cold:
                if min(inlet, outlet) < 12:
                    self.warm_since = None
                elif self.warm_since is None:
                    self.warm_since = monotonic
                elif monotonic-self.warm_since >= 180:
                    self.cold = False
            operating = any(data[key] for key in ('enabled', 'compressor_running', 'defrost', 'pump_running'))
            if operating or starting:
                self.hold_until = monotonic+180
                wanted, reason = True, 'SUNEX Betrieb' if operating else 'SUNEX Startvorlauf'
            elif self.cold:
                wanted = True
                reason = 'Frostschutz Haltezeit' if self.warm_since is not None else 'Frostschutz'
            elif monotonic < self.hold_until:
                wanted, reason = True, 'Nachlauf'
            elif monotonic-self.valid_since < 30:
                wanted, reason = True, 'Temperaturdaten stabilisieren'
            elif self.on and monotonic-self.on_since < 60:
                wanted, reason = True, 'Mindestlaufzeit'
            else:
                wanted, reason = False, 'SUNEX aus / Wasser warm'
        if wanted and not self.on:
            self.on_since = monotonic
        self.on = wanted
        return {'requested': wanted, 'reason': reason, 'data_valid': valid,
                'inlet_c': inlet if valid else None, 'outlet_c': outlet if valid else None,
                'frost_on_c': 10, 'frost_off_c': 12, 'max_age_s': 30,
                'afterrun_s': 180, 'frost_hold_s': 180,
                'frost_hold_remaining_s': (max(0, 180-(monotonic-self.warm_since))
                    if self.cold and self.warm_since is not None else None), 'at': now}
