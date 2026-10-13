# Define the cross-session re-entry evidence contract

Type: wayfinder:grilling
Status: open
Blocked by: [Measure Reference Realm peer re-entry](01-measure-reference-realm-peer-reentry.md), [Decide Pair process re-entry orchestration](02-decide-pair-process-reentry.md), [Calibrate the re-entry Create deadline](03-calibrate-reentry-create-deadline.md)

## Question

What attempt-level semantic record proves that Pair A observed one complete
Remote Avatar lifecycle across two distinct Pair B sessions, rather than a
local mirror, stale marker, or conflated sidecar?

## Answer criteria

- Specify the required ordered observer transcript: initial Create, first
  session's matching Removed, same-GUID Create after re-entry, valid movement
  updates and bounded terminal pose, then second matching Removed.
- Define how each event references the correct Pair B process/session while
  Pair A's observer sequence remains continuous; preserve per-process evidence
  and an attempt-level ordering oracle.
- Require the post-return Create pose and Pair B's fresh Entry Anchor to match
  on the same map within 0.25 m; require the bounded Replicated Move terminal
  pose to match under the same existing same-map/0.25 m contract.
- Keep Realm-observed and Rendered poses distinct. Only authenticated Realm
  updates may establish Create, Update, or Removed; screenshots are not a
  semantic oracle.
- Define how incomplete, duplicate, stale, foreign-GUID, and out-of-order
  session records fail closed without retaining a phantom marker.
