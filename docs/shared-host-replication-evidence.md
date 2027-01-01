# Final replication evidence

This finalizes an existing sealed PASS Machine Attempt. It does not launch
clients, reset Docker, replay review checkpoints, or modify the source attempt.
Use only the attempt reviewed by the human, never a failed or later attempt
at the same candidate SHA.

## Prepare the human-bound attestation

```sh
python3 scripts/validate-shared-host-replication-evidence.py describe \
  /absolute/path/to/artifacts/shared-host-replication/attempts/ATTEMPT_ID
```

The output is the exact closed attestation template with computed attempt,
candidate, capture and two pre-attestation digests. All checks default to
`FAIL`; it is not an approval. Save a new file outside the sealed attempt
(for example `artifacts/manual/replication-attestation.json`), set every check
and the result to `PASS` only for observations actually made during that
same live attempt, and optionally add a short non-sensitive visual note.
Do not change the five binding fields or the checked-in template.

The seven required human observations are:

- Distinct Pair windows and local identities.
- Readable amber Remote Avatar markers, counterpart GUIDs and presence.
- Observer `OBSERVED` versus `RENDERED` projection during both serial turns.
- Separate local/remote headings and pose sources.
- Readable scripted `PROJECTION SNAP`.
- Clean Pair B logout/removal: Pair A remains visible, remote marker absent.
- Camera/focus controls stay local and cannot mutate Remote Avatar truth.

## Curate and independently validate

```sh
python3 scripts/validate-shared-host-replication-evidence.py curate \
  /absolute/path/to/artifacts/shared-host-replication/attempts/ATTEMPT_ID \
  --manual-attestation artifacts/manual/replication-attestation.json

python3 scripts/validate-shared-host-replication-evidence.py validate \
  artifacts/shared-host-replication/bundles/ATTEMPT_ID
```

The finalizer byte-copies the eight provenance-listed inputs and machine
provenance to a private temporary sibling, re-hashes them, adds the bound
attestation and derived report, writes the manifest last, and runs a separate
validator process before exclusive atomic publication (`renamex_np` with
`RENAME_EXCL` on macOS, `renameat2` with `RENAME_NOREPLACE` on Linux). A second fresh process validates the published path before
the finalizer returns PASS; a detected mutation revokes only its own newly
published inode and retains the separate failure record. JSON schemas and file trees are
closed; both halves of the PNG must pass `scripts/validate-compositor-png.py`.
Retained leaves are read-only independent files. No new dependency is needed;
Python's standard library and the native exclusive rename are used. The private filesystem is owner-controlled; validation detects
concurrent changes but cannot prevent the owner or root from deliberately
rewriting already accepted evidence afterward.

The machine provenance table hashes only the original eight inputs. The
attestation subject table additionally hashes provenance, but never the
attestation, report or manifest. The final manifest separately hashes all
leaves except itself. These domains are distinct to prevent digest cycles.

The v1 sidecar's `movement_ready` is the current phase, so it is `false` in
the required final Offline sidecar. Historical Ready admission/review is
established by the sealed PASS machine provenance and accepted command
ledger, not by changing that terminal value. Final Realm health and child
cleanup are validated before curation; the final provenance is issued only
after those gates. No fresh Realm-health claim is made by this offline tool.

## Failure boundary

For an identified attempt, a rejected finalization retains only a closed,
redacted create-once record under
`artifacts/shared-host-replication/finalization-failures/ATTEMPT_ID/`.
It never changes the Machine Attempt, overwrites a bundle or reuses an earlier
failure. No raw exception text, paths, logs, account or credential material
are retained. An invalid path/overlapping ownership root is rejected before
writing. An unwritable failure destination is a hard error, not a PASS.
After a finalization failure, the contract requires a fresh Machine Attempt;
editing sealed evidence or automatically retrying is forbidden.

`--output-root` selects the separate artifact parent (defaults to this
checkout's `artifacts/shared-host-replication`); the final child ID is always
the Machine Attempt ID. Both sibling roots are private. Attempts may live
under the same artifact parent, but cannot overlap bundles or failures.

Run `python3 scripts/test-shared-host-replication-evidence.py` for isolated
CLI/fresh-process tests. They use synthetic artifacts, no Docker or clients.
`scripts/check.sh` includes that matrix.

This bundle proves only the bounded shared-host serial replication slice on the
host it names. Windows runtime, LAN, simultaneous movement, peer reconnect/persistence,
multiple remote avatars, terrain and gameplay remain deferred.
