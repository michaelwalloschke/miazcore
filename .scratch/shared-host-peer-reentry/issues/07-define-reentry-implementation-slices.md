# Define peer re-entry implementation slices and scope gates

Type: wayfinder:grilling
Status: open
Blocked by: [Decide Pair process re-entry orchestration](02-decide-pair-process-reentry.md), [Calibrate the re-entry Create deadline](03-calibrate-reentry-create-deadline.md), [Define the cross-session re-entry evidence contract](04-define-cross-session-evidence-contract.md), [Define re-entry failure and recovery boundaries](05-define-reentry-failure-and-recovery.md), [Specify peer re-entry acceptance evidence](06-specify-reentry-acceptance-evidence.md)

## Question

What smallest dependency-ordered implementation slices turn the resolved
re-entry decisions into an end-to-end, verifiable feature without reopening
accepted Shared-Host behavior or its explicit deferrals?

## Answer criteria

- Map every settled entry gate, exit gate, human checkpoint, live Realm
  requirement, failure case, and evidence artifact to an implementation slice
  and verification command.
- Preserve the existing protocol/session/presentation boundaries and the
  established Shared-Host orchestration, capture, reset, lock, and evidence
  mechanisms where they fit.
- Keep scripted negative verification separate from the successful live
  acceptance attempt.
- Make the final live re-entry proof, fresh SHA-bound evidence curation, and
  final Realm recovery/health explicit exit gates.
- Leave pose persistence, abrupt peer loss/recovery, simultaneous movement,
  multiple Remote Avatars, Windows runtime, LAN, and gameplay out of scope.
