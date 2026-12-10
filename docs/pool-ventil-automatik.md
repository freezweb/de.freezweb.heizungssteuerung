# Pool valve automation

Activated in Lanz on 2026-11-14 23:58 CET by explicit user request.

## Physical assignment

| Function | Output | Component retained for compatibility |
| --- | --- | --- |
| Pool charging pump | DO02 / DIO1 O2 | pumpe_bw_lade |
| Two-way valve open | DO12 / DIO1 O12 | sv_pool_auf |
| Two-way valve close | DO13 / DIO1 O13 | sv_pool_zu |

User confirmed suitable coupling relays for the 230 V actuator. Software
does not validate wiring direction or mechanical engagement. DO19 is unused
in this mode. DO07 filter control and SUNEX circulation DO23 are unchanged.

Enable `pool.ventil_automatik` with `pool.ventil_laufzeit_s: 120`.
The existing pool-bottom/WT cascade supplies the temperature demand.
The former `bw_oben` sensor measures the Pool heat-exchanger outlet, not
drinking water or pool-bottom temperature. Existing entity IDs, history,
parameter keys and `freigabe_brauchwasser` remain compatibility interfaces;
the HA names and operational display identify the Pool circuit.

## Operation and protections

- Unknown position requires 130 seconds closed reference with pump off.
- Position is estimated from relay process-image feedback and configured
  travel time. It is not measured shaft position or proof of flow.
- Every 20 seconds the opening target changes by at most +5 / -10 points,
  with a 0.4 K temperature deadband and 0.8 point positioning tolerance.
- Reversal requires both directions off and at least one second deadtime.
- Pump requires demand, valid temperatures, pressure permission and at
  least 5 percent estimated/target opening. Manual pump requests do not
  bypass these protections.
- Invalid temperatures, pressure/failsafe lock or WT outlet at target+2 K
  stop charging. Missing output feedback, simultaneous directions,
  unexpected direction and motion timeout latch a fault and stop outputs.
- A cycle gap over ten seconds invalidates position and requires reference.
- AO08 is a virtual manual percentage interface, not a physical analog
  actuator output. Raw direction hand commands do not override ownership.
- Fault recovery requires investigating the cause; a service restart
  clears controller memory and repeats the reference sequence.

Existing schedules, temperature targets, pressure protection and the
separate drinking-water/aroSTOR circulation remain unchanged.

## WT sensor recovery correction, 2026-11-15

The 00:21:06 CET incident was a one-cycle invalid WT sensor value. The
legacy 120-second storage restart lockout then kept the demand off until
00:23:06, causing the valve to close completely despite a cold Pool.

With valve automation enabled, a sensor-only interruption during active
charging now requires at least 30 continuous seconds of valid heat demand
instead of the legacy minimum-off timer. Pump shutdown and valve closing
on invalid data remain immediate. Repeated invalid samples restart the
confirmation; pressure/failsafe, disable, overtemperature or loss of demand
cancel the shortened recovery. Legacy storage mode retains its 120-second
timer. Valve reason transitions are also written to the service journal.

This fixes the excessive recovery delay, not the physical source of the
invalid measurement. Local replay preserves pump shutdown and reversal
deadtime and restarts before the valve fully closes. Live activation status
is recorded separately in the house workspace incident evidence directory
`tmp/pool-valve-incident-20261115`; do not infer deployment from this source.

Activated 2026-11-15 00:53:22 CET after a user-requested retry, with backup
`/opt/heizung/backups/pool-sensor-recovery-20261114T235321Z`. Both the staged
live-source copy and the installed source passed 144 selected tests. All
three installed-file hashes were independently read back. The reference
sequence and subsequent automatic pump output are recorded in the incident
directory. No sensor fault was deliberately injected into the running plant.

## Verification and rollback

135 selected tests passed against a staged copy of the actual RevPi source.
Local regression suite: 559 passed, one skipped, four subtests passed;
`test_nexus_service.py` excluded because its shared protocol dependency was
not installed in this local environment. Sixteen card rendering assertions
passed. Live reference, subsequent opening and pump interlock release were
observed through Home Assistant output telemetry. No forced heating or
physical fault injection was used. Mechanical movement/flow needs on-site
confirmation; temperature settling is not established by this short run.

Live backup: `/opt/heizung/backups/pool-final-20261114T225835Z`.
It includes the exact pre-change main program/settings and a manifest
recording the new module's previous absence. Restore only those files and
restart `heizung.service` for rollback. Preserve other live-source changes.
Local deployment, telemetry and dashboard/registry backups are under
`tmp/pool-final-20261114` in the house workspace.
