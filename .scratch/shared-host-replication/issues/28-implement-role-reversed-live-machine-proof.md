# Implement role-reversed live machine proof

Type: implementation
Status: resolved
Blocked by: [Implement proof-aware Pair client boundary](27-implement-proof-aware-pair-client-boundary.md)

## Objective

Run one lock-held, reset-scoped macOS Role-reversed Replication Proof that
proves serial Pair A-to-B and Pair B-to-A observer semantics, retains an
immutable Machine Attempt, and leaves the Reference Realm healthy.

## Entry gate

Ticket 27 is resolved, macOS Screen Recording is granted, the canonical Realm
and Placement Probe are healthy, and the checkout is clean.

## Scope

- Implement the foreground parent, canonical lock/reset/health flow, exact Pair
  child admission, serial controls, observer-only checks, bounded manual
  checkpoints, two-window ScreenCaptureKit capture, shutdown/removal proof,
  reaping, recovery, and Machine Attempt provenance.
- Use the closed runtime/attempt separation and diagnostics rules.

## Out of scope

- Final human-bound bundle PASS, final attestation validator, LAN/Windows,
  simultaneous movement, persistence proof, peer reconnect/crash handling, or
  generalized process management.

## Acceptance

1. [x] Fake-adapter script tests cover contention, admission, child identity,
   command ordering, deadlines, semantic mismatch, capture faults, cleanup,
   one recovery, retained lock on recovery failure, and no automatic retry.
2. [x] One reset-scoped live macOS run proves two distinct Metal windows, serial
   observer-only Replicated Moves, calibrated timing/tolerance, Pair B removal
   observed by Pair A, Pair A settlement, final reset, and final Realm health.
3. [x] Successful output is an immutable PASS Machine Attempt with closed
   provenance; failed attempts remain separate with redacted diagnostics.
4. [x] Runtime controls and attempt-only diagnostics never enter a final-bundle
   root.
5. [x] Contract/behavior scripts and complete workspace check pass.

## Required evidence

- Retained Machine Attempt with canonical semantic sidecars, capture metadata,
  provenance hash table, and final Realm health; no pixel-only semantic claim.

## Answer

Implemented and accepted at code candidate
`5ea016975f84a1a6de01f898e98611ac44740db4`. Live attempt
`20260930T121745Z-5ea016975f84` passed all five fresh operator checkpoints,
both serial semantic turns, exact dual-window ScreenCaptureKit capture,
bounded Pair B removal, Offline settlement, final reset/health and reaping;
the controller exited `0`. The immutable PASS Machine Attempt's eight hashes,
subject digest and read-only seal were independently verified.

The complete workspace check and full-ticket two-axis review passed without
actionable blockers. See [consolidated exit evidence](../research/28-role-reversed-live-machine-proof-exit.md)
for the retained artifact location, candidate binding and measured limits.
Final human-bound bundle curation remains Ticket 29, not this ticket.

## Comments

- 2026-09-30: Fresh candidate `5ea0169` completed attempt
  `20260930T121745Z-5ea016975f84` with Machine PASS, terminal exit `0`, five
  operator PASS confirmations, reaped children and final Realm health. The
  logout-write acknowledgement correction passed the unchanged removal limit
  at 19,654.292 ms. Exit evidence was independently audited; ticket resolved.
- 2026-09-30: Full-ticket review from `743f64e^` through `877cac3` found no
  remaining code blockers after schema/capture/cleanup and checkpoint fixes;
  `scripts/check.sh` and Swift typechecking passed. New live attempt
  `20260930T114853Z-877cac3aa360` passed Ready, A-turn, B-turn and Snap manual
  checks plus pixel-validated capture, but failed the Pair B removal deadline.
  Its retained summary is FAIL with reaped children and passed recovery health;
  runtime and lock were removed. Inspection identified an early shutdown ACK
  at queue admission rather than complete logout write. The correction is
  regression-tested at the transport and Bevy command boundaries; no deadline
  was widened and no automatic second live attempt was started.
- 2026-09-30: Live attempt `20260930T105839Z-964781455269` reached
  machine PASS after all five reviewer checkpoints, serial A-to-B/B-to-A
  turns, exact two-window ScreenCaptureKit capture, semantic Pair B removal,
  Pair A Offline settlement, final reset and final Realm health. Its eight
  source hashes, subject digest and read-only seal were independently checked
  in `/Users/michael/development/miazcore-ticket28-proof/artifacts/shared-host-replication/attempts/20260930T105839Z-964781455269`.
  This is not final exit acceptance: full-ticket review identified canonical
  evidence-schema mismatches, incomplete controller capture validation,
  missing responsive failure shutdown/offline settlement and incomplete
  boundary tests. The ticket remains claimed. A regression first reproduced
  late predicate acceptance; the controller now checks the clock after the
  predicate, with exact-limit/plus-one tests for all three calibrated limits.
- 2026-09-24: Attempt `20260924T200035Z-665f31279f96` stopped at
  `ManualReadyReview` because the controller was launched without an
  interactive reviewer. The retained attempt is FAIL with redacted diagnostics;
  recovery reset and health passed, and the Realm-test lock was released. The
  controller must be rerun from an interactive terminal to complete the manual
  checkpoints and dual-window capture.
- 2026-09-24: `scripts/check.sh` stopped in workspace Clippy with `-D warnings`
  on existing `clippy::chunks-exact-to-as-chunks` findings in
  `crates/client_protocol/tests/` and
  `crates/client_session/src/runtime.rs`; also on `clippy::too_many_lines` /
  `clippy::format_collect` in `crates/client_session/src/runtime.rs`. No Rust
  source was changed for this attempt.
- 2026-09-24: Attempt `20260924T204228Z-1ef5a866e809` reached `MovementReady`
  for both profiles, then stopped at `ManualReadyReview` after the user selected
  recovery rather than visual approval. The bounded 600-second review timed out;
  the attempt is FAIL, child processes were reaped, recovery reset/health passed,
  and the Realm-test lock was released. No turn, snap, removal, or capture proof
  was recorded.
- 2026-09-25: Attempt `20260925T091232Z-2e7e6efd657b` reached `MovementReady`
  for both profiles, then stopped at `ManualReadyReview`: no reviewer typed
  PASS within the 600-second window. The attempt is FAIL, child processes were
  reaped, recovery reset/health passed, the Realm-test lock was released, and
  the Realm is healthy. No turn, snap, removal, or capture proof was recorded.
  `.scratch/wowee-reference-value/` was relocated to /tmp for the clean-checkout
  gate and restored afterward; it remains untracked user work.
