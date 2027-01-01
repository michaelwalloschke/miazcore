#!/usr/bin/env bash
set -euo pipefail

# Runs the three machine-owned World-entry Acceptance gates once on one clean
# candidate. It deliberately does not retry failed commands: every invocation
# becomes a separately retained attempt under artifacts/.
root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
manual_attestation=""
if [[ "${1:-}" == "--manual-attestation" ]]; then
    manual_attestation="${2:-}"
fi
[[ -n "$manual_attestation" && -f "$manual_attestation" ]] || {
    echo "usage: $0 --manual-attestation <completed-attestation.json>" >&2
    exit 64
}
cd "$root"
[[ -z "$(git status --porcelain --untracked-files=all)" ]] || {
    echo "acceptance requires a clean candidate checkout" >&2
    exit 65
}
candidate_sha="$(git rev-parse HEAD)"
mkdir -p artifacts/world-entry-attempts
attempt="$(mktemp -d "artifacts/world-entry-attempts/$(date -u +%Y%m%dT%H%M%SZ)-${candidate_sha:0:12}.XXXXXX")"
bundle="artifacts/world-entry-acceptance/$(basename "$attempt")"
proof_output="$root/$attempt/proof-output"
mkdir -p "$attempt"/{logs,sidecars}
printf '%s\n' "$candidate_sha" >"$attempt/candidate_sha"

run_gate() {
    local name="$1"; shift
    local log="$attempt/logs/$name.log"
    if "$@" >"$log" 2>&1; then
        printf 'PASS\n' >"$attempt/$name.result"
    else
        printf 'FAIL\n' >"$attempt/$name.result"
        echo "World-entry Acceptance $name gate failed; retained: $log" >&2
        exit 1
    fi
}

retain_sidecar() {
    local gate="$1" source="$proof_output/$2" destination="$attempt/sidecars/$3"
    [[ -f "$source" ]] || {
        echo "World-entry Acceptance $gate gate did not retain required semantic evidence: $source" >&2
        exit 1
    }
    mv "$source" "$destination"
}

run_gate deterministic cargo test --locked -p client_protocol --tests
run_gate session cargo test --locked -p client_session
run_gate bevy scripts/check.sh
MIAZCORE_PROOF_OUTPUT_DIR="$proof_output" run_gate render scripts/render-smoke.sh
retain_sidecar render offline-diagnostic-world.png render.png
retain_sidecar render offline-diagnostic-world.json render.json
run_gate live-character scripts/live-character-selection.sh
# The capture adapter sees these proofs only when the client remains a direct
# child of the permission-bearing desktop process.
MIAZCORE_PROOF_OUTPUT_DIR="$proof_output" run_gate live-proof scripts/persisted-movement-smoke.sh
retain_sidecar live-proof persisted-movement-smoke.json persisted-movement.json
MIAZCORE_PROOF_OUTPUT_DIR="$proof_output" run_gate live-negatives scripts/persisted-movement-negative-probes.sh
retain_sidecar live-negatives persisted-movement-short-negative.json negative-short.json
retain_sidecar live-negatives persisted-movement-reconnect-unavailable.json negative-reconnect.json

python3 scripts/validate-acceptance-evidence.py curate "$bundle" "$candidate_sha" "$manual_attestation" "$attempt"
python3 scripts/validate-acceptance-evidence.py validate "$bundle"
echo "World-entry Acceptance passed: $bundle (diagnostic attempt retained: $attempt)"
