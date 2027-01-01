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
  cp "$root/scripts/validate-compositor-png.py" "$path/scripts/validate-compositor-png.py"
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
[[ "${FAKE_RUST_FAIL:-0}" != 1 ]] || exit 1
[[ "${FAKE_RUST_EMPTY:-0}" != 1 ]] || exit 0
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
 events=json.loads((directory/'sidecar.json').read_text())['events']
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
  with (directory.parents[4]/'shutdown-received').open('a') as log: log.write(profile+'\n')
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
python3 - "$1" "$2" "$3" "$4" <<'PY'
import json, os, pathlib, signal, struct, sys, time, zlib
def chunk(kind, data):
 return struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
mode=os.environ.get('FAKE_CAPTURE_MODE','valid')
color=b'\0\0\0' if mode=='black' else b'\x40\x80\x80'
row=b'\0'+color*2048
if mode=='half-black': row=b'\0'+b'\0\0\0'*1024+color*1024
if mode=='near-empty': row=b'\0'+color+b'\0\0\0'*2047
data=b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',2048,720,8,2,0,0,0))+chunk(b'IDAT',zlib.compress(row*720,0))+chunk(b'IEND',b'')
if mode=='empty': data=b''
if mode=='nonpng': data=b'\0'*255+b'\xff'
pathlib.Path(sys.argv[1]).write_bytes(data)
windows=[{'profile':profile,'pid':int(pid),'window_id':index,'title':f'Miazcore — Diagnostic World — PAIR {letter}','width':1024,'height':720} for index,(profile,pid,letter) in enumerate(zip(('pair-a','pair-b'),sys.argv[3:5],('A','B')),1)]
if mode=='duplicate': windows[1]['window_id']=1
if mode=='wrong-title': windows[1]['title']='another window'
if mode=='dimensions': windows[1]['width']=1025
if mode=='exit-race': os.kill(int(sys.argv[4]),signal.SIGTERM); time.sleep(.05)
pathlib.Path(sys.argv[2]).write_text(json.dumps({'schema':'miazcore.pair-window-capture.v1','backend':'wrong' if mode=='wrong-backend' else {'darwin':'ScreenCaptureKit','linux':'Hyprland'}[sys.platform],'windows':windows}))
PY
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
python3 - "$attempt" "$proof" <<'PY'
import hashlib, importlib.util, json, os, pathlib, sys, tempfile
from types import SimpleNamespace
root=pathlib.Path(sys.argv[1])
contracts={
 'versions': {'schema','candidate_sha','host','rust','realm','fixtures'},
 'commands': {'schema','commands'},
 'turns': {'schema','attempt_id','turns'},
 'capture': {'schema','attempt_id','candidate_sha','capture_sha256','backend','timestamp','windows','dimensions'},
 'machine-provenance': {'schema','attempt_id','candidate_sha','realm','machine_result','subject_files','subject_files_sha256'},
}
for name,keys in contracts.items():
 value=json.loads((root/f'{name}.json').read_text())
 assert set(value)==keys, (name,'canonical keys')
 assert value['schema']==f'miazcore.shared-host-replication-{name}.v1', (name,'canonical schema')
commands=json.loads((root/'commands.json').read_text())['commands']
assert [(row['profile'],row['revision'],row['command']) for row in commands]==[
 ('pair-a',1,'perform-role-turn'),('pair-b',1,'perform-role-turn'),
 ('pair-a',2,'show-projection-snap'),('pair-a',3,'idle'),
 ('pair-b',2,'request-clean-shutdown'),('pair-a',4,'request-clean-shutdown')]
assert all(row['acknowledged'] is True for row in commands)
capture=json.loads((root/'capture.json').read_text())
assert set(capture['dimensions'])=={'width','height'}
assert all(set(row)=={'profile','pid','window_id','title'} for row in capture['windows'])
turns=json.loads((root/'turns.json').read_text())['turns']
assert [row['revision'] for row in turns]==[1,1]
assert all(row['created_sequence'] < row['first_sequence'] < row['terminal_sequence'] for row in turns)
assert all(0 <= row['first_observed_ns']-row['watermark_ns'] <= 331_000_000 for row in turns)
assert all(0 <= row['terminal_observed_ns']-row['watermark_ns'] <= 508_000_000 for row in turns)
assert turns[0]['removal'] is None and turns[1]['removal']['sequence'] > turns[1]['terminal_sequence']
assert 0 <= turns[1]['removal']['observed_ns']-turns[1]['removal']['acknowledged_ns'] <= 19_760_000_000
provenance=json.loads((root/'machine-provenance.json').read_text())
subjects=provenance['subject_files']
assert list(subjects)==sorted(['candidate_sha','versions.json','commands.json','pair-a/sidecar.json','pair-b/sidecar.json','turns.json','capture.png','capture.json'])
assert all(hashlib.sha256((root/name).read_bytes()).hexdigest()==digest for name,digest in subjects.items())
assert hashlib.sha256(json.dumps(subjects,sort_keys=True).encode()).hexdigest()==provenance['subject_files_sha256']
assert all((root/name).stat().st_mode & 0o222 == 0 for name in [*subjects,'machine-provenance.json'])
spec=importlib.util.spec_from_file_location('role_proof_sidecar_test',sys.argv[2])
module=importlib.util.module_from_spec(spec); sys.modules[spec.name]=module; spec.loader.exec_module(module)
with tempfile.TemporaryDirectory() as directory:
 path=pathlib.Path(directory)/'sidecar.json'
 for coordinate in (float('inf'), float('-inf'), float('nan'), True):
  sidecar=json.loads((root/'pair-a/sidecar.json').read_text())
  sidecar['entry_anchor']['east']=coordinate
  path.write_text(json.dumps(sidecar))
  try: module.read_sidecar(path,'pair-a',sidecar['attempt_id'])
  except module.ProofFailure: pass
  else: raise AssertionError('invalid coordinate accepted')
with tempfile.TemporaryDirectory() as directory:
 runtime=pathlib.Path(directory)
 attempt=module.Attempt('review-test',runtime,runtime)
 for profile in module.PROFILES:
  (runtime/profile).mkdir()
  sidecar=json.loads((root/profile/'sidecar.json').read_text())
  sidecar['attempt_id']='review-test'; sidecar['movement_ready']=True
  sidecar['terminal'].update(state='active',failure_category=None,acknowledged_revision=None,command_result=None)
  sidecar['events']=[row for row in sidecar['events'] if row['kind']=='remote-created']
  (runtime/profile/'sidecar.json').write_text(json.dumps(sidecar))
  attempt.processes[profile]=SimpleNamespace(pid=1 if profile=='pair-a' else 2,poll=lambda:None)
 original_stdin,original_select=module.sys.stdin,module.select.select
 module.sys.stdin=SimpleNamespace(isatty=lambda:True,readline=lambda:'PASS\n')
 try:
  for mode in ('exit','fault'):
   attempt.processes['pair-a'].poll=lambda:None
   def fail_during_review(*args):
    if mode=='exit': attempt.processes['pair-a'].poll=lambda:1
    else:
     path=runtime/'pair-a/sidecar.json'; sidecar=json.loads(path.read_text())
     sidecar['terminal'].update(state='failed',failure_category='transport')
     path.write_text(json.dumps(sidecar))
    return ([module.sys.stdin],[],[])
   module.select.select=fail_during_review
   try: module.review('ManualReadyReview',attempt)
   except module.ProofFailure as error: assert ('child exited' if mode=='exit' else 'child fault') in str(error)
   else: raise AssertionError('child failure during review accepted')
 finally:
  module.sys.stdin=original_stdin; module.select.select=original_select
PY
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
[[ "$(wc -l < "$capture_failure/shutdown-received" | tr -d ' ')" == 2 ]] || fail "responsive children did not receive clean shutdown"
python3 - "$capture_failure/realm-calls" <<'PY'
import pathlib, sys
calls=pathlib.Path(sys.argv[1]).read_text().splitlines()
assert calls==['preflight','reset-state','health','wait-character-offline','reset-state','health'], calls
PY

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

for mode in nonpng empty black half-black near-empty wrong-backend duplicate wrong-title dimensions exit-race; do
  invalid="$tmp/capture-$mode"; fixture "$invalid"
  if FAKE_CAPTURE_MODE="$mode" run_proof "$invalid"; then fail "$mode capture was accepted"; fi
  [[ "$(rg -c '^reset-state$' "$invalid/realm-calls")" == 2 ]] || fail "$mode capture did not recover exactly once"
done

no_version="$tmp/no-version"; fixture "$no_version"
if FAKE_RUST_FAIL=1 run_proof "$no_version"; then fail "failed version collection was accepted"; fi
[[ ! -e "$no_version/realm-calls" ]] || fail "failed version collection mutated Realm"
empty_version="$tmp/empty-version"; fixture "$empty_version"
if FAKE_RUST_EMPTY=1 run_proof "$empty_version"; then fail "empty version collection was accepted"; fi
[[ ! -e "$empty_version/realm-calls" ]] || fail "empty version collection mutated Realm"
