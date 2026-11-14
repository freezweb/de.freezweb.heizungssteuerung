# NEXUS M18: isolated bus service

## Runtime

`heizung-nexus.service` runs alongside `heizung.service`, using its own Python
environment. It does not restart or import the main hardware I/O process.
`heizung.nexus_service` is the sole owner of the configured RS485 gateway.
Home Assistant uses MQTT discovery and commands; it must not poll that gateway
independently. The native unit retains all safety functions.

Runtime config: `/opt/heizung/config/nexus.json`. It contains the gateway host,
port, path to the existing protected MQTT config and durable JSON state path.
Credentials remain in the existing protected config/vault, never in this repo.
No database is created. Dependencies: sunex-nexus-protocol 0.0.3.dev0,
paho-mqtt 2.1.0 and PyYAML 6.0.3; verify the exact wheel hash in deployment logs.

MQTT namespace: `heizung/nexus`. All decoded data, register values, write inhibition
and command outcome are published in `state`. Commands under `command/+` are
non-retained; retained or stale commands are rejected. `availability` has an
offline last will. Sensor entities expire after 45 seconds.

## Dashboard and edits

The existing heating dashboard has a `nexus` view and a link in the heat-pump-1
popup. The view includes temperatures, statuses, ordinary operating controls,
all 271 configuration words and 43 status words. The temporary pool controls
were removed on 2026-11-08, after SUNEX was connected to the house heating circuit.

Normal setpoints are editable with readback. Numeric engineering parameters
require a 10-minute service authorization, native unit and compressor off.
Mode changes also require unit/compressor
off. Uncertain or reserved registers remain read-only. The M18 readings at
0x00B0/0x00B1 contradict the supplied ranges and are explicitly read-only.
Factory reset, manual compressor/valve bypass and forced defrost are omitted.
Writes are not retried. An uncertain write latches persistent write inhibition;
inspect native settings and audit evidence
before any manual recovery. Do not clear a latch merely to retry a command.

## Current hydraulic arrangement and retirement

As confirmed by the user on 2026-11-13, the oil boiler is now hydraulically
removed. SUNEX supplies the common heating circuit, including pool storage
charging through the existing DO02 / pumpe_bw_lade. The pool valve actuator is
not installed yet. The former oil-boiler pressure contact remains installed
for the whole plant: DI12 / I_12, NC_SAFE_HIGH. Do not remove this protection
when retiring the oil source. Oil-source permission stays disabled.
The old vl_sammel probe is not a replacement for the house supply measurement;
house supply is SUNEX water outlet. The native heating target controls inlet
temperature, not the hotter outlet.

On 2026-11-13 the existing main-controller storage cascade was enabled via
the brauchwasser sink, with pool target 36.5 C unchanged, storage maximum
45 C and source reserve 5 K. DO02 was returned from Hand-On to Auto only after
the automatic storage demand was active. Native SUNEX heating setpoint
0x0091 remains unchanged at 50 C. The separate future pool-mixer sink remains
disabled. See pool-speicher-kaskade.md for the current control path and limits.

The temporary pool supervisor, its settings, floor input, oil-isolation
subscriptions and automatic target writes are removed, not merely disabled.
Old pool commands are rejected before bus access. Old settings are discarded
on state migration while last-write time, rolling write ledger and uncertainty
latch remain intact. Retained discovery tombstones remove the 16 retired HA
entities without purging recorder history. All general register entities remain.

The service only executes explicit fresh commands and reads device state; it no
longer runs a pool target loop. The global limit of 48 writes per rolling day,
five-second minimum spacing, compare-before-write and verified readback remain.
Restarting the communication service does not stop the heat pump or change its
last native target. Separate main-controller routing changes are not implemented
by this retirement; do not infer independent source dispatch from UI cleanup.

## Historical acceptance, 2026-11-06

2026-11-06: 50 focused tests pass on the RevPi. Live HA target 38 -> 37 -> 38 C
was echoed and read back; all other 270 configuration words stayed unchanged.
Local pool settings did not write to the bus while disabled. Service editing
was rejected while the compressor was running. The supervisor was then enabled
at 38 C with oil exclusion confirmed and no native faults. An isolated service
restart restored the enabled supervisor without another write. A real outer-loop
step to 37 C waited for the normal 600-second spacing and was written/read back
by the supervisor; both targets were then restored to 38 C and supervision
re-enabled. All other configuration words remained unchanged. This is communication
and control-path acceptance, not long-term proof of pool temperature convergence.

Rollback: stop/disable only `heizung-nexus.service`, restore the targeted service
files/protocol package from the recorded backup, and remove only the added
NEXUS dashboard view/link if needed. Native settings remain at their last
confirmed values. Never restart the main controller as part of this rollback.
Retirement tests cover legacy-state migration, obsolete commands, read-only
polling, all 314 register entities and the preserved write/flow/service guards.
Preserve a single bus owner and coordinate the main plant's demand interface
separately. Never restore old pool-enabled state as part of a rollback into the
new physical topology, or clear a newer uncertain-write latch using an old backup.
