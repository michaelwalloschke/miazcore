# Measure Reference Realm peer re-entry

Type: wayfinder:task
Status: claimed

## Question

What does the local Reference Realm actually emit and how long does it take
when the same Pair B Character cleanly logs out and re-enters while Pair A stays
in one continuous World session?

This is a human-present, reset-scoped local Realm measurement, not an AFK
source-only investigation. Run three independent samples under the existing
Realm-test lock and fixture reset/health boundaries. In each sample, retain the
semantic order and shared-clock timings for Pair B's first `MovementReady`,
clean logout, Pair A's matching `Removed`, Realm offline settlement, a fresh
Pair B process reaching `MovementReady`, Pair A's same-GUID `Created` and
updates, the bounded post-return move, and the final `Removed`.

## Answer criteria

- Use Pair A and Pair B's existing Fixture Profiles and the same Pair B
  Character/GUID in both sessions; never overlap the two Pair B sessions.
- Require both Realm-offline and observer-`Removed` before starting the second
  Pair B process. Record process/session identity so the two sessions cannot be
  conflated.
- Capture the fresh Pair B Entry Anchor, re-entry `Created` pose, terminal
  observed move pose, removal events, and monotonic event timings. Do not use a
  database position or infer Realm state from process exit.
- Repeat from a canonical reset for all three samples; finish each with
  offline settlement, reset, and a passing Realm health check. Do not retry a
  failed sample in place or hide its retained failure evidence.
- Report whether the same GUID is re-created, the maximum observed
  MovementReady-to-Created delay, and the observed update cadence needed to
  calibrate a separate bounded deadline.
- Treat the second session's Entry Anchor as a new baseline; make no claim about
  pose persistence across logout.
