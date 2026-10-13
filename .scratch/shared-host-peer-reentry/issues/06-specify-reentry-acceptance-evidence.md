# Specify peer re-entry acceptance evidence

Type: wayfinder:grilling
Status: open
Blocked by: [Calibrate the re-entry Create deadline](03-calibrate-reentry-create-deadline.md), [Define the cross-session re-entry evidence contract](04-define-cross-session-evidence-contract.md), [Define re-entry failure and recovery boundaries](05-define-reentry-failure-and-recovery.md)

## Question

What exact machine and human evidence closes the re-entry implementation
without borrowing an attestation from the previous candidate or overstating
what pixels establish?

## Answer criteria

- Specify one reset-scoped successful Machine Attempt with per-process semantic
  sidecars, an attempt-level lifecycle record, exact dual-window capture,
  cleanup/reaping, final reset, and final Realm health.
- Require one fresh human visual confirmation that Pair A shows the returned
  same-GUID Remote Avatar marker while both expected windows are present.
- Curate a separate final Evidence Bundle bound to the new candidate SHA; only
  the new re-entry-specific human check is attested here. Do not copy prior
  candidate attestations or infer lifecycle success from image content.
- Keep failed attempts separate, immutable, and redacted; do not automatically
  retry a failed live attempt.
- Reuse the established validator/finalizer boundary where possible rather
  than inventing a second curation system.
