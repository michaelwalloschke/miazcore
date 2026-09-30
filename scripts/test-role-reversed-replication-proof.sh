#!/usr/bin/env bash
set -euo pipefail

root="$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")/.." && pwd)"
proof="$root/scripts/role-reversed-replication-proof.py"
tmp="$(mktemp -d "${TMPDIR:-/tmp}/miazcore-role-proof.XXXXXX")"
# Successful retained attempts are intentionally read-only; make only this
# disposable test fixture writable again before its existing cleanup removes it.
trap 'chmod -R u+w "$tmp"; rm -rf "$tmp"' EXIT

fail() { echo "role-reversed proof behavior test failed: $*" >&2; exit 1; }

python3 - "$proof" <<'PY'
import importlib.util, sys
spec = importlib.util.spec_from_file_location("role_proof_clock_test", sys.argv[1])
module = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
original = module.time.monotonic_ns
try:
    for limit in (module.FIRST_UPDATE_NS, module.STOP_UPDATE_NS, module.REMOVAL_NS):
        for completion in (limit, limit + 1):
            clock = iter((0, completion))
            module.time.monotonic_ns = lambda: next(clock)
            try:
                result = module.wait_for(lambda: "observed", limit, "late", absolute=True)
            except module.ProofFailure:
                assert completion > limit, "exact deadline rejected"
            else:
                assert completion <= limit and result == "observed", "late predicate accepted"
finally:
    module.time.monotonic_ns = original
PY

fixture() {
  local path="$1"
  mkdir -p "$path"/{.scratch/learning-client,infra/azerothcore/fixtures,artifacts/shared-host-replication,scripts,bin,target/debug}
  cp "$proof" "$path/scripts/role-reversed-replication-proof.py"
  printf 'fixture provenance a\n' >"$path/infra/azerothcore/fixtures/reference-pair-a-character.pdump.sha256"
  printf 'fixture provenance b\n' >"$path/infra/azerothcore/fixtures/reference-pair-b-character.pdump.sha256"
  printf 'services:\n  realm:\n    image: test@sha256:deadbeef\n' >"$path/infra/azerothcore/compose.yaml"
cat >"$path/infra/azerothcore/realm" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
printf '%s\n' "$1" >>realm-calls
if [[ "$1" == reset-state && "${FAKE_RECOVERY_FAIL:-0}" == 1 && "$(rg -c '^reset-state$' realm-calls)" -gt 1 ]]; then exit 1; fi
exit 0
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
profile=sys.argv[sys.argv.index('--fixture-profile')+1]
directory=pathlib.Path(sys.argv[sys.argv.index('--shared-host-proof-dir')+1])
attempt=json.loads((directory/'admission.json').read_text())['attempt_id']
guid={'pair-a':'00000000000000aa','pair-b':'00000000000000bb'}[profile]
peer='pair-b' if profile=='pair-a' else 'pair-a'; peer_guid={'pair-a':'00000000000000aa','pair-b':'00000000000000bb'}[peer]
pose={'map_id':0,'east':1.0 if profile=='pair-a' else 4.0,'north':2.0,'elevation':3.0,'orientation':0.0}
def sidecar(events, rev=None, command=None, offline=False, snap=False):
 return {'schema':'miazcore.shared-host-replication-sidecar.v1','attempt_id':attempt,'profile':profile,'guid':guid,'entry_anchor':pose,'movement_ready':True,'events':events,'terminal':{'state':'offline' if offline else 'active','failure_category':None,'acknowledged_revision':rev,'command_result':command,'projection_snap_acknowledged':snap}}
events=[{'sequence':1,'kind':'remote-created','remote':{'guid':peer_guid,'realm_observed_pose':pose,'fault_category':None},'submitted':None}]
def write(value):
 temp=directory/f'.sidecar.{os.getpid()}.tmp'; temp.write_text(json.dumps(value)); os.replace(temp,directory/'sidecar.json')
def write_other(path, value):
 temp=path.with_name(f'.sidecar.{os.getpid()}.tmp'); temp.write_text(json.dumps(value)); os.replace(temp,path)
write(sidecar(events))
revision=0
while True:
 command_path=directory/'command.json'
 if not command_path.exists(): time.sleep(.005); continue
 try: command=json.loads(command_path.read_text())
 except json.JSONDecodeError: continue
 if command['revision']==revision: time.sleep(.005); continue
 revision=command['revision']; kind=command['command']
 if kind=='perform-role-turn':
  other=directory.parent/peer/'sidecar.json'
  for _ in range(200):
   if other.exists(): break
   time.sleep(.005)
  if os.environ.get('FAKE_DELAY_FIRST'): time.sleep(float(os.environ['FAKE_DELAY_FIRST']))
  value=json.loads(other.read_text()); first=dict(pose); first['east']+=1; value['events'].append({'sequence':len(value['events'])+1,'kind':'remote-updated','remote':{'guid':guid,'realm_observed_pose':first,'fault_category':None},'submitted':None}); write_other(other,value)
  stopped=dict(pose); stopped['east']+=3
  events.append({'sequence':len(events)+1,'kind':'movement-submitted','remote':None,'submitted':{'pose':stopped,'stopped':True}})
  acknowledged=revision + (1 if os.environ.get('FAKE_BAD_ACK') == '1' else 0)
  write(sidecar(events,acknowledged,kind))
  if os.environ.get('FAKE_DELAY_TERMINAL'): time.sleep(float(os.environ['FAKE_DELAY_TERMINAL']))
  value=json.loads(other.read_text()); value['events'].append({'sequence':len(value['events'])+1,'kind':'remote-updated','remote':{'guid':guid,'realm_observed_pose':stopped if os.environ.get('FAKE_SEMANTIC_MISMATCH') != '1' else pose,'fault_category':None},'submitted':None}); write_other(other,value)
 elif kind=='show-projection-snap': write(sidecar(events,revision,kind,snap=True))
 elif kind=='request-clean-shutdown':
  write(sidecar(events,revision,kind,offline=True))
  other=directory.parent/peer/'sidecar.json'
  for _ in range(200):
   if other.exists(): break
   time.sleep(.005)
  value=json.loads(other.read_text()); value['events'].append({'sequence':len(value['events'])+1,'kind':'remote-removed','remote':{'guid':guid,'realm_observed_pose':None,'fault_category':None},'submitted':None}); write_other(other,value)
  break
 else: write(sidecar(events,revision,kind))
PY
  cat >"$path/scripts/fake-capture" <<'EOF'
#!/usr/bin/env bash
set -euo pipefail
[[ "${FAKE_CAPTURE_FAIL:-0}" != 1 ]] || exit 1
python3 - "$1" <<'PY'
import pathlib, sys
pathlib.Path(sys.argv[1]).write_bytes(b'\0' * 255 + b'\xff')
PY
printf '{"schema":"miazcore.pair-window-capture.v1","backend":"ScreenCaptureKit","windows":[{"profile":"pair-a","pid":%s,"window_id":1,"title":"Miazcore — Diagnostic World — PAIR A","width":1,"height":1},{"profile":"pair-b","pid":%s,"window_id":2,"title":"Miazcore — Diagnostic World — PAIR B","width":1,"height":1}]}' "$3" "$4" >"$2"
EOF
  chmod +x "$path/infra/azerothcore/realm" "$path/bin/cargo" "$path/bin/rustc" "$path/target/debug/learning_client" "$path/scripts/fake-capture"
  git -C "$path" init -q; git -C "$path" config user.email test@example.invalid; git -C "$path" config user.name test; git -C "$path" add .; git -C "$path" commit -qm fixture
}

run_proof() {
  local path="$1"; shift
  PATH="$path/bin:$PATH" MIAZCORE_ROLE_PROOF_ROOT="$path" MIAZCORE_ROLE_PROOF_TEST_ADAPTER=1 MIAZCORE_ROLE_PROOF_REALM="$path/infra/azerothcore/realm" MIAZCORE_ROLE_PROOF_CLIENT="$path/target/debug/learning_client" MIAZCORE_ROLE_PROOF_CAPTURE="$path/scripts/fake-capture" python3 "$proof" "$@"
}

success="$tmp/success"; fixture "$success"; run_proof "$success"
attempt="$(find "$success/artifacts/shared-host-replication/attempts" -mindepth 1 -maxdepth 1 -type d)"
[[ -f "$attempt/machine-provenance.json" ]] || fail "success lacks provenance"
rg -q '"machine_result": "PASS"' "$attempt/machine-summary.json" || fail "success was not PASS"
[[ ! -e "$success/.scratch/learning-client/.realm-test.lock" ]] || fail "success retained lock"
[[ ! -d "$success/.scratch/shared-host-replication/runtime"/* ]] || fail "success retained runtime controls"
[[ "$(rg -c '^reset-state$' "$success/realm-calls")" == 2 ]] || fail "success did not reset twice"

held="$tmp/held"; fixture "$held"; mkdir "$held/.scratch/learning-client/.realm-test.lock"
if run_proof "$held"; then fail "lock contention was accepted"; fi
[[ ! -e "$held/realm-calls" ]] || fail "contention mutated realm"

capture_failure="$tmp/capture-failure"; fixture "$capture_failure"
if FAKE_CAPTURE_FAIL=1 run_proof "$capture_failure"; then fail "capture failure was accepted"; fi
failed_attempt="$(find "$capture_failure/artifacts/shared-host-replication/attempts" -mindepth 1 -maxdepth 1 -type d)"
rg -q '"machine_result": "FAIL"' "$failed_attempt/machine-summary.json" || fail "failure lacks retained summary"
[[ ! -f "$failed_attempt/machine-provenance.json" ]] || fail "failure wrote provenance"
[[ ! -e "$capture_failure/.scratch/learning-client/.realm-test.lock" ]] || fail "recoverable capture failure retained lock"
[[ "$(rg -c '^reset-state$' "$capture_failure/realm-calls")" == 2 ]] || fail "failure did not recover exactly once"

mismatch="$tmp/mismatch"; fixture "$mismatch"
if FAKE_SEMANTIC_MISMATCH=1 run_proof "$mismatch"; then fail "semantic mismatch was accepted"; fi
[[ "$(rg -c '^reset-state$' "$mismatch/realm-calls")" == 2 ]] || fail "semantic mismatch did not recover exactly once"

unrecovered="$tmp/unrecovered"; fixture "$unrecovered"
if FAKE_CAPTURE_FAIL=1 FAKE_RECOVERY_FAIL=1 run_proof "$unrecovered"; then fail "unrecovered failure was accepted"; fi
[[ -d "$unrecovered/.scratch/learning-client/.realm-test.lock" ]] || fail "failed recovery released lock"

late_first="$tmp/late-first"; fixture "$late_first"
if FAKE_DELAY_FIRST=.4 run_proof "$late_first"; then fail "late first observer update was accepted"; fi
[[ "$(rg -c '^reset-state$' "$late_first/realm-calls")" == 2 ]] || fail "late first update retried proof"

late_terminal="$tmp/late-terminal"; fixture "$late_terminal"
if FAKE_DELAY_TERMINAL=.6 run_proof "$late_terminal"; then fail "late terminal observer update was accepted"; fi

bad_ack="$tmp/bad-ack"; fixture "$bad_ack"
if FAKE_BAD_ACK=1 run_proof "$bad_ack"; then fail "wrong command acknowledgement was accepted"; fi
