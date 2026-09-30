# Role-reversed live machine proof: exit evidence

Ticket: [28 – Implement role-reversed live machine proof](../issues/28-implement-role-reversed-live-machine-proof.md)

## Accepted candidate and retained attempt

Code candidate: `5ea016975f84a1a6de01f898e98611ac44740db4`.
The later ticket-closure commit changes documentation only; it does not replace
this tested candidate or modify the sealed attempt.

Attempt: `20260930T121745Z-5ea016975f84`, retained at
`/Users/michael/development/miazcore-ticket28-proof/artifacts/shared-host-replication/attempts/20260930T121745Z-5ea016975f84`.

The actual `scripts/role-reversed-replication-proof.sh` run exited `0` after
canonical initial reset/health, two independent native macOS Pair clients,
serial role turns, exact two-window ScreenCaptureKit capture, Pair B removal,
both Offline settlements, final reset/health, and child reaping.
`machine-summary.json` records `PASS`, `cleanup: reaped`, and
`final_realm_health: passed`. `diagnostics.json` is empty.

The operator supplied five fresh PASS confirmations during this same attempt:
Ready, A-to-B, B-to-A, presentation-only Projection Snap, and Removal. These
checkpoint confirmations are not Ticket 29's final SHA-bound attestation.

## Semantic and visual evidence

The two GUIDs are distinct (`0000000000000002`, `0000000000000003`). Both
terminal sidecars are Offline with no failure category. Each observer has
the counterpart's pre-existing Created record and ordered Updated records;
Pair A additionally has Pair B's Removed record at sequence 25.

| Turn | First observation | Terminal observation | Submitted-to-observed delta |
| --- | ---: | ---: | ---: |
| Pair A → Pair B | 71.420 ms | 405.874 ms | 0.232 m |
| Pair B → Pair A | 82.813 ms | 441.065 ms | 0.000 m |

Both moves are within the required 2–4 m envelope, on the same map. Both
observation times satisfy the unchanged 331/508 ms limits, and both pose
comparisons satisfy 0.25 m. Pair B removal took 19,654.292 ms from its
acknowledgement after the complete logout-request write, below the unchanged
19,760 ms limit. The accepted ledger contains only the two serial turns,
Pair A snap/restoration barrier, Pair B shutdown, and Pair A shutdown.

`capture.png` is a pixel-validated 2560×752 composite of exactly the two
distinct child windows. Closed capture metadata binds their distinct PIDs,
window IDs, exact PAIR A/B titles, ScreenCaptureKit backend and capture hash.
Visual inspection confirms both local capsules, remote markers, GUID and
observed/rendered rows. Pixels do not establish the semantic assertions above.
Metal is established separately by the actual native build fingerprints and
locked WGPU platform configuration: Metal is enabled, while Apple GLES
(`angle`), Apple Vulkan (`vulkan-portability`) and `noop` are absent. Metal is
therefore the only compiled native backend for these macOS clients. No
adapter-log line is claimed; transient child logs were warning-level only.

## Independent integrity and verification

- Independently recomputed all eight canonical source SHA-256 hashes and the
  sorted subject-table digest:
  `b9df8d53ef3a4985e21344d6621b52b74b06a58eb10007d2f3b43ed023e3d478`.
- Verified candidate binding, regular single-link files, read-only file modes
  `0400`, directory modes `0500`, and no symlinks throughout the attempt.
- Independently checked turn/event references, stopped submissions, movement
  distances, map/tolerance comparisons, fixed deadlines and matching removal.
- Verified that the attempt's ephemeral runtime directory and Realm-test lock
  were removed. No runtime commands or unrestricted child logs are retained
  in the Machine Attempt or placed in a final-bundle root.
- `PATH=/Users/michael/.cargo/bin:$PATH scripts/check.sh` passed again after the
  live proof: workspace fmt/check/Clippy/tests, dependency boundary,
  acceptance/placement/role-proof behavior tests and Windows compile-tripwire.
- `swiftc -typecheck scripts/macos-pair-window-capture.swift` and
  `git diff --check` passed during closure verification.
- Full-ticket Spec and Standards reviews used `743f64e^` (`a61098fe…`) through
  `5ea0169`: no actionable Spec blocker and no hard Standards breach. The
  optional one-line capture-wrapper heuristic was left unchanged.

Earlier failed attempts remain separate and unmodified. This closes the
Machine Attempt implementation only. Ticket 29 still owns final evidence
curation, its human-bound attestation, report and manifest; no final bundle,
Windows runtime, persistence or peer-reconnect acceptance is claimed here.
