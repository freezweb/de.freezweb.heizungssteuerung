# EG flow-led trial, 2026-12-01

User-authorized trial. The EG mixed supply is the leading control variable;
existing room writers trim/limit the six external-mode TRVs. No controller,
heat-pump, hydraulic protection, pool or OG settings are changed.

Current status: ON since 2026-12-01 06:27:40 UTC at the user's explicit request
to continue despite the existing communication fault, which also affects
legacy PID operation. Full actuator delivery and thermal stability are NOT
proven. Do not stop this trial merely because the same known radio fault
recurs; retain all safety limits and intervene for new safety faults or
demonstrated deterioration. The corridor exclusion remains active.

One authorized EG gateway restart preserved all six identities and external
control modes. Two Wohnzimmer valves acknowledged opening16->36 and Bad EG
also acknowledged changed positions; Wohnzimmer3 again reported connect_failed.
Fresh advertisements do not prove working command delivery. No restart loop
or firmware update was performed. Targeted Shelly-BLU gateway restarts are now
authorized without a new question, not global controller or pump restarts.
Leading evidence: workspace acceptance-user-continuation.json and policy.json.

## Ownership and rollback

- Mode helper: `input_boolean.heizung_eg_vorlaufgefuehrt`.
- Existing supply owner: automation ID
  `heizung_heizkreise_witterungsgefuehrte_vorlaufanforderung`.
- Existing demand sender: `heizung_sync_gebaeudeanforderungen_revpi`.
- Room writer IDs: Wohnzimmer `1765450339857`, Kueche `1766341907699`,
  Bad EG `1765873135232`, Flur EG `1766000471228`.
- Turning the helper OFF, or disabling the supply leader, returns the room
  writers to their previous PID outputs. Gains, targets and schedules remain
  unchanged. Do not disable the room writers to disable this mode.
- Full rollback and guarded deployment:
  workspace `tmp/eg-flow-led-20261201/manage.py`; original six live configs in
  `before.json`, candidates in `candidate.json`. `rollback` refuses conflicting
  concurrent configuration edits. It does not force an old flow setpoint over
  a later user change. Check physical acknowledgements after rollback.

## Trial policy

Only Wohnzimmer, Kueche and Bad EG lead the EG flow temperature. The user
explicitly excludes the corridor as a heat-demand reference because of the
cat flap and leaky doors. Its valve remains locally controlled and it receives
the available supply, but its shortfall neither raises the flow nor blocks
lowering it, including with the mode helper OFF. This exception is not a new
lower room setpoint. Full configuration rollback restores the original
cascade too; do not do that merely to turn off the new valve behavior.

For automatic rooms, a valid temperature at/below target requests 100% opening.
Between target and target+0.3 K the requested opening tapers to zero in 5-point
steps. At/above target+0.3 K, or with invalid/stale room data, close the valve.
Opening rises by no more than 20 percentage points per observed position step,
with at least 175 seconds since the last position change (three-minute ramp).
The initial 10-point/minute ramp was reduced after live communication errors.
Zero/safety closure
is immediate. Existing sequential Wohnzimmer commands/acknowledgements and Bad
EG integral protections remain. Manual PID mode keeps its previous behavior.

Freshness limits: 6 hours for the three sleeping Shelly WLAN room sensors;
5 minutes for Bad EG's enabled `sensor.bthome_sensor_f8a9_paket_id`. The
temperature entity alone does not update its HA timestamp for every unchanged
temperature broadcast. A fresh passive advertisement (20.1 C, age23s) was
observed while that entity was over30min old. Packet-ID is the freshness
source; the numeric temperature still comes from the original temperature
entity. No missing value is converted into a valid room temperature. The
packet diagnostic was enabled via the entity registry, not a sensor reset.
These are maximum admissible ages, not an assurance of measurement quality.
Daily review must check real reporting intervals. Manufacturer packet format:
https://shelly-api-docs.shelly.cloud/docs-ble/Devices/BLU/ht/

Supply bounds remain 25..35 C. The leader raises/lower by 0.5 K only after ten
continuous minutes of the corresponding condition. All three leading rooms
at target (largest deficit <=0.05 K): lower even when valves remain open.
Deficit >0.3 K and valve >=85%: consider raising only if measured supply tracks
within 1 K and inlet is at least 2 K above requested supply. Missing/stale
feedback, actuator mismatch or manual control blocks supply adjustments.
The corridor does not participate in this decision. These starting parameters
are conservative trial values, not a finished hydraulic balance.

No EG window contact has been positively identified. Do not claim physical
window detection there. Existing reduced room setpoints are respected; the
separate OG bedroom window logic remains untouched.

The sender uses actual valve openings for active circulation. Wide-open valves
must not be interpreted as nominal heat output. For compatibility with existing
staging, `leistung_kw` remains a PID-based estimate, counting only open circuits;
source is `ha_eg_vorlaufmodus_pid_schaetzung`. It is not measured thermal power.
The old PIDs still run as a fallback and estimate, not as the active EG valve
controller in this mode. Do not tune them as if their output were the valve
command while the mode is ON.

## Acceptance and follow-up

36 HA template/input checks cover legacy/OG regression (apart from the expressly
requested corridor exception), bounds, stale data,
manual operation, actuator mismatch, supply shortage, dwell continuity,
opening-rate limits and the cold-corridor exception. Live service acceptance
is not actuator proof: use the gateway's fresh position reports and completed
natural automation traces. Neither proves physical water flow. Also inspect
still-running traces: a later `failed_single` skip can otherwise hide an earlier
service error in the actual active run.

Evidence and live observations: workspace `tmp/eg-flow-led-20261201/`.
Daily task `raumregler-lanz-t-glich-abstimmen` owns further evaluation. Reset
EG stability counting at activation; wait at least 24h and a real heating cycle
before ordinary further tuning. Do not compensate deficient heat supply with
PID gains. Evaluate corridor shortfall separately as an accepted limitation,
not an excuse to hide errors in the three leading rooms. Retain the three-day
stability criteria for those rooms and the unchanged OG controllers.
