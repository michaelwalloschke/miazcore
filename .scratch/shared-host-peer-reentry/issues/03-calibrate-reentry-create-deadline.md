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

- Use the parent's signed observation of same-GUID `Created` minus the second
  Pair B session's `MovementReady`. A negative sample means the parent saw
  `Created` first; zero means both were first seen in one poll. Neither
  establishes the Realm's emission timing. An already observed `Created`
  needs no additional wait once Pair B is ready.
- Use Ticket 01's three complete reset-scoped samples and observed update
  cadence to choose a deterministic allowance and document its derivation.
- Keep the existing same-map and 0.25 m Create-pose and terminal-move
  comparisons unchanged unless evidence demonstrates they cannot be met.
- Specify exact-deadline and deadline-plus-one behavior for the deterministic
  contract tests.
