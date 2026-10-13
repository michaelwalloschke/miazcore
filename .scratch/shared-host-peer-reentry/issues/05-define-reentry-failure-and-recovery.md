# Define re-entry failure and recovery boundaries

Type: wayfinder:grilling
Status: open
Blocked by: [Decide Pair process re-entry orchestration](02-decide-pair-process-reentry.md), [Define the cross-session re-entry evidence contract](04-define-cross-session-evidence-contract.md)

## Question

What terminal result and cleanup behavior is required when the second Pair B
Login or World entry fails, times out, or reaches EOF after the first session
has been removed?

These negative cases are deterministic scripted tests only. The live acceptance
attempt remains the successful re-entry flow and does not deliberately stop or
fault the local Realm.

## Answer criteria

- Define the closed failure category and stage evidence for Login failure,
  World failure, timeout, and EOF.
- Pair A must remain free of a false/stale Remote Avatar after the first
  `Removed`; a failed second session must not create or update one.
- No automatic retry or reuse of Pair B's first session, cipher, command, or
  evidence is permitted.
- The orchestrator must stop/join children, settle both fixtures offline,
  recover by the canonical reset, and require Realm health before reporting a
  recovered failure; recovery failure retains the lock and evidence.
- Test exact failure, cleanup, and health outcomes through the existing
  scripted transport/controller seams rather than injecting them into the live
  happy-path attempt.
