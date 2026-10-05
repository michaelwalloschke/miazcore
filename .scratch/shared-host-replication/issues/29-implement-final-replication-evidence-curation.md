# Implement final replication evidence curation

Type: implementation
Status: resolved
Blocked by: [Implement role-reversed live machine proof](28-implement-role-reversed-live-machine-proof.md)

## Objective

Turn one successful immutable Machine Attempt and its bounded manual review into
a closed, independently validated Final Evidence Bundle.

## Entry gate

Ticket 28 has produced a retained immutable PASS Machine Attempt with canonical
sidecars, capture, versions, final Realm health, and valid pre-attestation
provenance digests.

## Scope

- Validate the closed manual attestation and the Machine Attempt provenance.
- Byte-copy and re-hash only canonical source files into the closed bundle,
  write the report and final manifest, and publish only a fresh complete bundle.
- Preserve failed finalization as a separate redacted sibling record without
  mutating the Machine Attempt.

## Out of scope

- New Remote Avatar behavior, a new live proof, retry/recovery policy, a second
  World-entry Acceptance, LAN, Windows runtime, or manual timing measurement.

## Acceptance

1. [x] Finalization rejects missing/extra files or directories, symlinks/hard-links,
   mutable/mismatched provenance inputs, duplicate bundle IDs, wrong hashes,
   wrong attempt/candidate/capture binding, malformed/secret-bearing
   attestation, and digest cycles.
2. [x] The final bundle contains exactly its approved closed files, including
   machine provenance, two semantic sidecars, capture, manual attestation,
   report, and manifest; runtime controls and diagnostics are absent.
3. [x] A failed curation or attestation creates only the separate redacted
   finalization-failure record and cannot alter a closed Machine Attempt or
   publish a PASS bundle.
4. [x] A fresh validator process accepts a successful bundle only after final Realm
   health and all automatic/manual gates validate.
5. [x] Validator/curation tests and complete workspace check pass.

## Required evidence

- One independently revalidated Final Evidence Bundle bound to its Machine
  Attempt by candidate, attempt ID, provenance, capture, and hashes.

## Answer

Implemented the closed finalizer/independent validator and thirteen-test CLI
matrix, integrated into the complete workspace check. The operator explicitly
confirmed all seven manual checks for the original sealed Machine Attempt
`20260930T121745Z-5ea016975f84`; the SHA-bound attestation was then curated with
the canonical inputs into the fresh, read-only twelve-file Final Evidence
Bundle of that ID. Independent fresh-process validation and a separate hash,
binding, tree and byte-copy audit passed. All source hashes, inodes, link
counts and permissions remained unchanged.

Finalizer code/check revision: `e08c8a74cf738b820d405d223a990c592a7b0331`.
Live client candidate remains `5ea016975f84a1a6de01f898e98611ac44740db4`.
Spec/Standards review covered the entire ticket from `0f0a539`; all actionable
findings were resolved with regression evidence. Later closure is docs-only.

See [consolidated exit evidence](../research/29-final-replication-evidence-curation-exit.md)
and [operation instructions](../../../docs/shared-host-replication-evidence.md).
No new live proof, Windows/LAN runtime, persistence or gameplay claim is made.
