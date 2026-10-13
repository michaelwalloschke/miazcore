#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/miazcore-peer-reentry.XXXXXX")"
trap 'chmod -R u+w "$tmp" 2>/dev/null || true; rm -rf "$tmp"' EXIT

fail() { echo "peer re-entry measurement test failed: $*" >&2; exit 1; }

fixture() {
    local path="$1"
    mkdir -p "$path/scripts" "$path/bin" "$path/target/debug" "$path/.scratch/learning-client" \
        "$path/infra/azerothcore/fixtures"
    cp "$root/scripts/measure-peer-reentry.py" "$root/scripts/role-reversed-replication-proof.py" "$path/scripts/"
    printf 'fixture a\n' >"$path/infra/azerothcore/fixtures/reference-pair-a-character.pdump.sha256"
    printf 'fixture b\n' >"$path/infra/azerothcore/fixtures/reference-pair-b-character.pdump.sha256"
    printf 'services:\n  realm:\n    image: test@sha256:deadbeef\n' >"$path/infra/azerothcore/compose.yaml"
    cat >"$path/infra/azerothcore/realm" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf '%s %s\n' "$1" "${2:-}" >>"$MIAZCORE_TEST_REALM_LOG"
if [[ "$1" == reset-state && -n "${MIAZCORE_RESET_COMPLETION_FILE:-}" ]]; then
    printf 'reset-complete\n' >"$MIAZCORE_RESET_COMPLETION_FILE"
fi
EOF
    cat >"$path/bin/cargo" <<'EOF'
#!/usr/bin/env bash
exit 0
EOF
    cat >"$path/bin/rustc" <<'EOF'
#!/usr/bin/env bash
echo 'rustc fake'
EOF
    cat >"$path/target/debug/learning_client" <<'PY'
#!/usr/bin/env python3
import json, os, pathlib, sys, time

profile = sys.argv[sys.argv.index('--fixture-profile') + 1]
directory = pathlib.Path(sys.argv[sys.argv.index('--shared-host-proof-dir') + 1])
attempt = json.loads((directory / 'admission.json').read_text())['attempt_id']
session = directory.parent.name
sample_root = directory.parents[1]
sample_name = sample_root.name
sample_number = int(sample_name.split('-')[-1])
is_return = profile == 'pair-b' and 'return' in session
guid = {'pair-a': '00000000000000aa', 'pair-b': '00000000000000bb'}[profile]
local_guid = '00000000000000cc' if is_return and os.environ.get('FAKE_BAD_B2_GUID') == '1' else guid
pair_a_guid = '00000000000000aa'
pose = {'map_id': 0, 'east': 1.0 if profile == 'pair-a' else 4.0, 'north': 2.0, 'elevation': 3.0, 'orientation': 0.0}
events = []

def event(sequence, kind, remote=None, submitted=None):
    return {'sequence': sequence, 'kind': kind, 'remote': remote, 'submitted': submitted}

def remote(ident, observed):
    return {'guid': ident, 'realm_observed_pose': observed, 'fault_category': None}

def sidecar(revision=None, command=None, offline=False):
    return {
        'schema': 'miazcore.shared-host-replication-sidecar.v1',
        'attempt_id': attempt, 'profile': profile, 'guid': local_guid,
        'entry_anchor': pose, 'movement_ready': True, 'events': events,
        'terminal': {'state': 'offline' if offline else 'active', 'failure_category': None,
                     'acknowledged_revision': revision, 'command_result': command,
                     'projection_snap_acknowledged': False},
    }

def write(path, value):
    temp = path.with_name(f'.{path.name}.{os.getpid()}.tmp')
    temp.write_text(json.dumps(value))
    os.replace(temp, path)

observer_path = sample_root / f'sample-{sample_number}-pair-a' / 'pair-a' / 'sidecar.json'
if profile == 'pair-b':
    for _ in range(500):
        if observer_path.is_file(): break
        time.sleep(.005)
    observer = json.loads(observer_path.read_text())
    observer['events'].append(event(len(observer['events']) + 1, 'remote-created', remote(guid, pose)))
    write(observer_path, observer)
    events.append(event(1, 'remote-created', remote(pair_a_guid, {
        'map_id': 0, 'east': 1.0, 'north': 2.0, 'elevation': 3.0, 'orientation': 0.0,
    })))

write(directory / 'sidecar.json', sidecar())
revision = 0
while True:
    command_path = directory / 'command.json'
    if not command_path.is_file():
        time.sleep(.005); continue
    try: command = json.loads(command_path.read_text())
    except json.JSONDecodeError:
        time.sleep(.005); continue
    if command['revision'] == revision:
        time.sleep(.005); continue
    revision, kind = command['revision'], command['command']
    if kind == 'perform-role-turn':
        first = dict(pose); first['east'] += 1.0
        stopped = dict(pose); stopped['east'] += 3.0
        events.append(event(len(events) + 1, 'movement-submitted', submitted={'pose': stopped, 'stopped': True}))
        write(directory / 'sidecar.json', sidecar(revision, kind))
        observer = json.loads(observer_path.read_text())
        observer['events'].append(event(len(observer['events']) + 1, 'remote-updated', remote(guid, first)))
        observer['events'].append(event(len(observer['events']) + 1, 'remote-updated', remote(guid, stopped)))
        write(observer_path, observer)
    elif kind == 'request-clean-shutdown':
        write(directory / 'sidecar.json', sidecar(revision, kind, offline=True))
        if profile == 'pair-b':
            observer = json.loads(observer_path.read_text())
            observer['events'].append(event(len(observer['events']) + 1, 'remote-removed', remote(guid, None)))
            write(observer_path, observer)
        break
    else:
        write(directory / 'sidecar.json', sidecar(revision, kind))
PY
    chmod +x "$path/infra/azerothcore/realm" "$path/bin/cargo" "$path/bin/rustc" "$path/target/debug/learning_client"
    git -C "$path" init -q
    git -C "$path" config user.email test@example.invalid
    git -C "$path" config user.name test
    git -C "$path" add .
    git -C "$path" commit -qm fixture
    mkdir -p "$path/.scratch/wowee-reference-value"
    printf 'private scratch\n' >"$path/.scratch/wowee-reference-value/note.md"
}

run_measurement() {
    local path="$1"; shift
    PATH="$path/bin:$PATH" \
        MIAZCORE_TEST_REALM_LOG="$path/realm-calls" \
        MIAZCORE_PEER_REENTRY_ROOT="$path" \
        MIAZCORE_PEER_REENTRY_REALM="$path/infra/azerothcore/realm" \
        MIAZCORE_PEER_REENTRY_CLIENT="$path/target/debug/learning_client" \
        MIAZCORE_PEER_REENTRY_CARGO="$path/bin/cargo" \
        MIAZCORE_PEER_REENTRY_TEST_ADAPTER=1 "$@" python3 "$path/scripts/measure-peer-reentry.py"
}

success="$tmp/success"; fixture "$success"
run_measurement "$success" || fail "three-sample fake measurement did not pass"
attempt="$(find "$success/artifacts/peer-reentry-research/attempts" -mindepth 1 -maxdepth 1 -type d)"
[[ -f "$attempt/provenance.json" ]] || fail "success lacks provenance"
python3 - "$attempt" "$success/realm-calls" <<'PY'
import json, pathlib, sys
root = pathlib.Path(sys.argv[1])
data = json.loads((root / 'measurement.json').read_text())
assert data['machine_result'] == 'PASS'
assert len(data['samples']) == 3
assert data['same_guid_recreated'] is True
assert len(data['observed_update_cadence_ns']) == 3
assert data['maximum_movement_ready_to_created_ns'] == max(data['movement_ready_to_created_ns'])
provenance = json.loads((root / 'provenance.json').read_text())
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

bad_return="$tmp/bad-return"; fixture "$bad_return"
if FAKE_BAD_B2_GUID=1 run_measurement "$bad_return"; then fail "wrong re-entry GUID was accepted"; fi
failed="$(find "$bad_return/artifacts/peer-reentry-research/attempts" -mindepth 1 -maxdepth 1 -type d)"
[[ -f "$failed/failure.json" && -d "$failed/partial-sidecars" ]] || fail "failure evidence was not retained"
[[ ! -e "$bad_return/.scratch/learning-client/.realm-test.lock" ]] || fail "recovered failure retained Realm lock"
[[ "$(rg -c '^reset-state ' "$bad_return/realm-calls")" == 2 ]] || fail "failure recovery did not reset exactly once"

echo 'peer re-entry measurement runner contract passed'
