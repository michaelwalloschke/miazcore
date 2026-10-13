# Decide Pair process re-entry orchestration

Type: wayfinder:grilling
Status: open

## Question

How should the parent-owned proof orchestrator represent Pair B's first and
second client processes while Pair A stays continuously online, without
reusing stale controls or merging unrelated session evidence?

The settled constraints are a new Pair B process for the same Fixture Profile
and Character, new transport/cipher, no automatic retry, and a re-entry gate
after both Realm-offline and Pair A's matching `Removed` observation. Decide
the parent state transitions, process reaping/replacement boundary, session
identifiers, and how command revisions and runtime directories remain unique
across both Pair B processes.

## Answer criteria

- Preserve one foreground parent as the owner of the Realm-test lock, reset,
  Pair child processes, recovery, and final health check.
- Pair A's process and remote-observer session remain alive from the initial
  Pair B session through the second Pair B session.
- The first Pair B process must acknowledge complete clean logout, publish its
  terminal Offline evidence, and be reaped before the second process starts.
- The second process must use the same profile/Character but distinct process
  identity, transport/cipher, control workspace, and immutable session
  evidence; no old command or sidecar revision may be accepted as new progress.
- Failure is terminal for this attempt; preserve the failed attempt and use a
  separate fresh reset for any later run.
