"""Classify native first-stage frost circulation without masking real faults."""
import math


def start_faults_clear(data):
    faults = data.get('faults')
    if not isinstance(faults, (tuple, list)):
        return False
    if not faults:
        return True
    if tuple(faults) != ('primary_antifreeze',):
        return False
    if data.get('enabled') is not False or data.get('compressor_running') is not False:
        return False
    if data.get('flow_switch_closed') is not True:
        return False
    # A cold/unknown water circuit must never use this status-only exception.
    for key in ('water_inlet_temperature', 'water_outlet_temperature'):
        value = data.get(key)
        if type(value) not in (int, float) or not math.isfinite(value) or not 12 <= value <= 65:
            return False
    return True
