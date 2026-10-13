# Chart the Clean Peer Re-entry Slice

Type: wayfinder:map
Status: open

## Destination

Reach a decision-complete, implementation-ready plan for one serial, clean
same-Character peer re-entry against the local Reference Realm: Pair A remains
in its World session while Pair B logs out, settles offline, and starts a fresh
process. Pair A observes the same Realm GUID return, move, and disappear again.

## Notes

- The full re-entry feature remains planned; Ticket 01 implements only its
  reset-scoped Realm measurement, with feature code gated on later tickets.
- Consult `CONTEXT.md`, the accepted Shared-Host map, `docs/adr/`, `/grilling`,
  and `/domain-modeling` in each session.
- macOS and loopback only. Reuse the existing Fixture Pair, realm lock/reset,
  health and evidence conventions; no credentials in arguments, logs, or
  sidecars.
- Human-approved flow: one B-to-A cycle; Pair A stays online. Pair B's first
  process logs out cleanly. Pair B may re-enter only after the Realm reports
  offline and Pair A has observed `Removed` for that GUID. A second Pair B
  process uses the same Fixture Profile and Character, with a fresh transport
  and cipher. Pair A then observes `Created` and updates for that same GUID.
- After re-entry, compare Pair A's `Created` pose to Pair B's fresh Entry Anchor
  on the same map within 0.25 m, then repeat the existing bounded Replicated
  Move and terminal same-map/0.25 m comparison. Pair A must observe a second
  `Removed` after Pair B's final clean logout.
- The second session's Entry Anchor is a new movement baseline. No pose
  persistence or pre-/post-logout position equality is claimed.
- Deterministic tests cover Login/World errors, timeout, and EOF. The live run
  covers the successful flow, cleanup, and final Realm health. Reuse existing
  timing/distance limits; calibrate the new MovementReady-to-Created deadline
  from three reset-scoped measurements.
- Final evidence is a new immutable Machine Attempt and separately curated,
  SHA-bound Evidence Bundle with one fresh human visual confirmation of the
  returned marker. Do not carry old manual attestations onto a new candidate.

## Decisions so far

<!-- Resolved child tickets will be linked here, one gist per ticket. -->

## Not yet specified

- Whether the existing session, presentation, and proof-control boundaries need
  changes beyond the attempt-level process/evidence coordination is not yet
  clear; let the process and evidence decisions expose that boundary before
  creating implementation slices.

## Out of scope

- Abrupt peer loss, crash detection/recovery, automatic retry, or transport
  reconnect within the same process.
- Pose persistence across logout, or any database-derived success oracle.
- Simultaneous movement, additional accepted clients or Remote Avatars, and
  generalized multiplayer/session management.
- Windows runtime, LAN/cross-host access, terrain, collision, or gameplay.
