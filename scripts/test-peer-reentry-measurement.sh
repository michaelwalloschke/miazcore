#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
python="$(python3 -I -S -B -c 'import sys; print(sys.executable)')"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/miazcore-peer-reentry.XXXXXX")"
trap 'chmod -R u+w "$tmp" 2>/dev/null || true; rm -rf "$tmp"' EXIT

fail() { echo "peer re-entry measurement test failed: $*" >&2; exit 1; }

fixture() {
    local path="$1"
    mkdir -p "$path/bin" "$path/target/debug" "$path/.scratch/learning-client" \
        "$path/infra/azerothcore/fixtures"
    printf 'fixture a\n' >"$path/infra/azerothcore/fixtures/reference-pair-a-character.pdump.sha256"
    printf 'fixture b\n' >"$path/infra/azerothcore/fixtures/reference-pair-b-character.pdump.sha256"
    printf 'services:\n  realm:\n    image: test@sha256:deadbeef\n' >"$path/infra/azerothcore/compose.yaml"
    cp "$root/scripts/fixtures/peer-reentry/fake-realm.sh" "$path/infra/azerothcore/realm"
    cp "$root/scripts/fixtures/peer-reentry/fake-cargo.sh" "$path/bin/cargo"
    cp "$root/scripts/fixtures/peer-reentry/fake-learning-client.py" "$path/target/debug/learning_client"
    chmod +x "$path/infra/azerothcore/realm" "$path/bin/cargo" "$path/target/debug/learning_client"
    printf '%s\n' 'echo BASH_ENV_HOOK >>"$MIAZCORE_TEST_REALM_LOG"' >"$path/bash-env"
    printf '%s\n' "from pathlib import Path; Path('$path/python-startup-hook-ran').touch()" >"$path/sitecustomize.py"
    mkdir -p "$path/.scratch/wowee-reference-value"
    printf 'private scratch\n' >"$path/.scratch/wowee-reference-value/note.md"
}

run_measurement() {
    local path="$1"; shift
    PATH=/nonexistent \
        MIAZCORE_TEST_REALM_LOG="$path/realm-calls" \
        MIAZCORE_PEER_REENTRY_ROOT="$path" \
        MIAZCORE_PEER_REENTRY_REALM="$path/infra/azerothcore/realm" \
        MIAZCORE_PEER_REENTRY_CLIENT="$path/target/debug/learning_client" \
        MIAZCORE_PEER_REENTRY_CARGO="$path/bin/cargo" \
        MIAZCORE_PEER_REENTRY_TEST_ADAPTER=1 "$@" "$python" -I -S -B "$root/scripts/measure-peer-reentry.py"
}

success="$tmp/success"; fixture "$success"
BASH_ENV="$success/bash-env" PYTHONPATH="$success" run_measurement "$success" || fail "three-sample fake measurement did not pass"
attempt="$(find "$success/artifacts/peer-reentry-research/attempts" -mindepth 1 -maxdepth 1 -type d)"
[[ -f "$attempt/provenance.json" ]] || fail "success lacks provenance"
python3 - "$attempt" "$success/realm-calls" <<'PY'
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
data = json.loads((root / 'measurement.json').read_text())
assert data['machine_result'] == 'PASS'
assert data['test_only'] is True
assert len(data['samples']) == 3
assert data['same_guid_recreated'] is True
assert len(data['observed_update_cadence_ns']) == 3
assert data['movement_ready_to_created_ns'] == [sample['timings']['movement_ready_to_created_ns'] for sample in data['samples']]
assert data['maximum_movement_ready_to_created_ns'] == max(data['movement_ready_to_created_ns'])
provenance = json.loads((root / 'provenance.json').read_text())
assert provenance['test_only'] is True
assert 'completed-samples.json' in provenance['subjects']
for number, sample in enumerate(data['samples'], 1):
    assert sample['sample'] == number
    assert sample['sessions']['pair-b-first']['guid'] == sample['sessions']['pair-b-return']['guid']
    assert sample['sessions']['pair-b-first']['pid'] != sample['sessions']['pair-b-return']['pid']
    assert (root / f'sample-{number:02d}/pair-a-sidecar.json').is_file()
    assert (root / f'sample-{number:02d}/pair-b-first-sidecar.json').is_file()
    assert (root / f'sample-{number:02d}/pair-b-return-sidecar.json').is_file()
assert sum(line.startswith('reset-state ') for line in pathlib.Path(sys.argv[2]).read_text().splitlines()) == 4
PY
[[ ! -e "$success/.scratch/learning-client/.realm-test.lock" ]] || fail "success retained Realm lock"
[[ ! -d "$success/.scratch/shared-host-peer-reentry/runtime"/* ]] || fail "success retained runtime controls"
[[ -f "$success/.scratch/wowee-reference-value/note.md" ]] || fail "success altered unrelated user scratch"
[[ ! -e "$success/python-startup-hook-ran" ]] || fail "Python startup hook escaped fixture isolation"
if rg -q '^BASH_ENV_HOOK$' "$success/realm-calls"; then
    rg -n '^' "$success/realm-calls" >&2
    fail "Bash startup hook escaped fixture isolation"
fi

bad_return="$tmp/bad-return"; fixture "$bad_return"
if FAKE_BAD_B2_GUID=1 run_measurement "$bad_return"; then fail "wrong re-entry GUID was accepted"; fi
failed="$(find "$bad_return/artifacts/peer-reentry-research/attempts" -mindepth 1 -maxdepth 1 -type d)"
[[ -f "$failed/failure.json" && -d "$failed/partial-sidecars" ]] || fail "failure evidence was not retained"
PYTHONDONTWRITEBYTECODE=1 "$python" -I -S -B - "$failed/failure.json" <<'PY'
import json, pathlib, sys
assert json.loads(pathlib.Path(sys.argv[1]).read_text())['test_only'] is True
PY
[[ ! -e "$bad_return/.scratch/learning-client/.realm-test.lock" ]] || fail "recovered failure retained Realm lock"
[[ "$(rg -c '^reset-state ' "$bad_return/realm-calls")" == 2 ]] || fail "failure recovery did not reset exactly once"

echo 'peer re-entry measurement runner contract passed'
