# Final replication evidence curation: exit evidence

Ticket: [29 – Implement final replication evidence curation](../issues/29-implement-final-replication-evidence-curation.md)

## Candidates and accepted evidence

Implementation and fully checked finalizer revision:
`e08c8a74cf738b820d405d223a990c592a7b0331`.
The later closure commit changes only tracker/map/exit documentation.

The accepted live Machine Attempt remains
`20260930T121745Z-5ea016975f84`, with tested client candidate
`5ea016975f84a1a6de01f898e98611ac44740db4`. These identities are deliberately
not replaced by the later finalizer revision.

Source: `/Users/michael/development/miazcore-ticket28-proof/artifacts/shared-host-replication/attempts/20260930T121745Z-5ea016975f84`.
Final bundle: `/Users/michael/development/miazcore/artifacts/shared-host-replication/bundles/20260930T121745Z-5ea016975f84`.

On 2026-10-05 the operator explicitly confirmed all seven required checks for
that original attempt, candidate and capture. This supplements the original
five live checkpoints; no review was invented, replayed or copied from another
attempt. The separate ignored manual input is
`artifacts/manual/shared-host-replication-attestation-20260930T121745Z-5ea016975f84.json`.

## Exact binding and integrity

| Domain | SHA-256 |
| --- | --- |
| Machine eight-source subject table | `b9df8d53ef3a4985e21344d6621b52b74b06a58eb10007d2f3b43ed023e3d478` |
| Capture PNG | `67ccf6127454d68bed27912b570674e20ca613ec2a77fe15c491e7d4e2cbffd6` |
| Pre-attestation manifest header | `8d625ffe6471837c43c2a1f99b9c723b74aa201e5f7b7b1af4ebc861d3787f67` |
| Nine-file pre-attestation subject table | `fd9f90b36bedff07808fb468768e69cd25cafbbc583ff4261c1a971a0229abf1` |
| Final manual attestation | `3735dd0b143c3925c6ad686fb18358a4f8bb03948331c0157c318379c6909c6e` |
| Derived report | `3bdb8c2d7ce95e2e2645c35953dcfc6a677ef0b1883f871dedc2cf4ae7f9906e` |
| Final manifest | `8743984d7f25bebb5e5c02fe00631999952b5d743b021abfff6afa0a27d2069f` |

The independent audit recomputed every source, subject and final file hash;
recomputed the attestation digests from the actual manifest header/table;
checked exact candidate/attempt/capture equality and seven PASS results;
and confirmed exactly twelve independent regular files plus only the two
approved Pair directories. Runtime commands, summary and diagnostics are not
in the bundle. Nine copied leaves are byte-identical to the Machine Attempt.

A separate before/after audit of every Machine Attempt entry, including
attempt-only records, proved identical hashes, inode identities, link counts
and permissions. The source stays sealed; no earlier attempt was modified.
The source machine summary records final Realm health `passed` and cleanup
`reaped`. No new live Realm run, reset or current-health claim was needed or
made during this offline curation.

## Verification

The actual finalization exited zero:

```sh
python3 scripts/validate-shared-host-replication-evidence.py curate \
  /Users/michael/development/miazcore-ticket28-proof/artifacts/shared-host-replication/attempts/20260930T121745Z-5ea016975f84 \
  --manual-attestation artifacts/manual/shared-host-replication-attestation-20260930T121745Z-5ea016975f84.json
```

The finalizer validated source PASS/health/cleanup, byte-copied only canonical
inputs into a private temporary sibling, re-hashed copies, bound the approved
attestation, wrote the manifest last, ran fresh-process validation, and used
native macOS exclusive atomic publication. A second fresh process validated
the published path before success. Another operator-style invocation then
exited zero with `Final Evidence Bundle: PASS`:

```sh
python3 scripts/validate-shared-host-replication-evidence.py validate \
  artifacts/shared-host-replication/bundles/20260930T121745Z-5ea016975f84
```

`PATH=/Users/michael/.cargo/bin:$PATH scripts/check.sh` passed on `e08c8a7`:
workspace formatting/check/Clippy/tests, dependency boundary, World-entry
acceptance tests, the new thirteen-test CLI matrix with rejection subcases,
placement/proof scripted contracts and behavior, and the Windows compile
tripwire. The final run exited zero; expected negative-fixture error messages
are assertions, not failed real attempts. The retained execution log is
`/tmp/miazcore-ticket29-check-encoding-final.log` (not bundled).

Tests exercise closed trees, missing/extra files/directories, symlinks and
hard-links, mutable sources, wrong hashes and candidate/attempt/capture binding,
unknown/duplicate JSON keys, non-finite numbers, stale commands, remote-source
substitution, GUID/lifecycle/order/map/pose/deadline violations, black image
regions, missing/FAIL checks, encoded/path/sensitive notes, digest cycles,
duplicate IDs, create-once redacted failure retention and source preservation.
Real CLI race tests prove copy corruption, an externally created empty target,
concurrent rejected finalization and published-path corruption cannot yield a
successful finalization. Owned publication rollback does not delete a foreign
destination or change the source.

Spec and Standards reviews used the operator-approved full baseline
`0f0a539ad33f85e6080726e694ecfc32d37df734`, covering all three implementation
commits. Review-found encoding, pre-hash scan and publication/concurrency gaps
were fixed with red/green regression tests. Final Spec: no actionable code
finding. Final Standards: no documented breach or actionable smell; repeated
test PNG encoding was consolidated. `git diff --check` passed.

## Acceptance scope

This closes the bounded, serial macOS Shared-Host Replication Slice and its
human-bound Final Evidence Bundle. It does not reopen World-entry Acceptance
or claim Windows runtime, LAN/cross-host behavior, simultaneous movement,
peer reconnect/persistence, multiple Remote Avatars, terrain or gameplay.
The owner-controlled private filesystem can be validated for concurrent
changes, but no protection against deliberate later owner/root rewriting is
claimed. Operation instructions are in
[`docs/shared-host-replication-evidence.md`](../../../docs/shared-host-replication-evidence.md).
