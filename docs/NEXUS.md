# NEXUS M18: isolated bus service and temporary pool supervisor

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

MQTT namespace: `heizung/nexus`. All decoded data, register values, pool status
and command outcome are published in `state`. Commands under `command/+` are
non-retained; retained or stale commands are rejected. `availability` has an
offline last will. Sensor entities expire after 45 seconds.

## Dashboard and edits

The existing heating dashboard has a `nexus` view and a link in the heat-pump-1
popup. The view includes temperatures, statuses, ordinary operating controls,
the temporary pool settings, all 271 configuration words and 43 status words.

Normal setpoints are editable with readback. Numeric engineering parameters
require a 10-minute service authorization, native unit and compressor off,
and the pool supervisor disabled. Mode changes also require unit/compressor
off. Uncertain or reserved registers remain read-only. The M18 readings at
0x00B0/0x00B1 contradict the supplied ranges and are explicitly read-only.
Factory reset, manual compressor/valve bypass and forced defrost are omitted.
Writes are not retried. An uncertain write latches persistent write inhibition
and disables pool supervision; inspect native settings and audit evidence
before any manual recovery. Do not clear a latch merely to retry a command.

## Temporary hydraulic arrangement

Pool -> pump -> filter -> storage -> NEXUS -> Steinbach -> pool.
With the oil pool-loading path inactive, NEXUS inlet is the returning pool
water. The native heating target controls this inlet, not the hotter outlet.
The liner-under-foil sensor is shown separately and is not a verified bulk
water reference. An independent basin-water comparison remains necessary.

The outer supervisor delegates the fast loop to NEXUS and writes only bounded
target changes. Defaults: target 38 C, correction 0 K, inlet-target maximum
40 C, soft outlet operating limit 48 C, 1 K steps, 600-second minimum write
spacing and 24 writes per rolling 24 hours. The global service cap is 48
writes per rolling day. These are software operating limits, not independent
hardware safety cut-outs. There is no oil, circulation-pump or compressor-start
command in the supervisor. Installation does not enable it automatically.

Oil exclusion requires live main-controller heartbeat, pool sink release off,
DO19/pumpe_pool off and pool heating activity off. These are controller
indications, not independent proof of hydraulic isolation. Missing indications,
faults, defrost or missing flow/pump indications inhibit target writes. Native
manual target/mode/enable changes take priority and suspend supervision.
On communication loss, the last native target remains in force. Disabling the
supervisor does not stop the heat pump; use its ordinary enable control.

## Acceptance and rollback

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
For final heat-network integration, disable/remove this temporary supervisor
before allowing another controller to own its target. Preserve a single bus
owner and coordinate the main plant's demand interface separately.
