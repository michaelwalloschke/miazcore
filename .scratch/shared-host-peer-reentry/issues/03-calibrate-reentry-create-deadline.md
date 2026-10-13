# Calibrate the re-entry Create deadline

Type: wayfinder:grilling
Status: open
Blocked by: [Measure Reference Realm peer re-entry](01-measure-reference-realm-peer-reentry.md)

## Question

What bounded deadline should govern Pair A's observation of Pair B's new
Remote Avatar `Created` after the second Pair B process reaches
`MovementReady`?

Reuse the established shared-clock, three-reset-sample measurement method and
existing create/removal/movement deadlines where they apply. Do not infer a
new deadline from one sample or broaden unrelated tolerances.

## Answer criteria

- Start the new interval at the second Pair B session's `MovementReady` and end
  it at Pair A's real Realm-observed `Created` for the same GUID.
- Use Ticket 01's three complete reset-scoped samples and observed update
  cadence to choose a deterministic allowance and document its derivation.
- Keep the existing same-map and 0.25 m Create-pose and terminal-move
  comparisons unchanged unless evidence demonstrates they cannot be met.
- Specify exact-deadline and deadline-plus-one behavior for the deterministic
  contract tests.
