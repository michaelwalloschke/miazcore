#!/usr/bin/env python3
"""Curate one sealed Machine Attempt; independently validate its closed bundle."""
from __future__ import annotations

import argparse
import base64
import binascii
import ctypes
from datetime import datetime
import hashlib
import importlib.util
import json
import math
import os
from pathlib import Path
import re
import shutil
import stat
import subprocess
import sys
import tempfile

# Reuse the machine writer's public evidence readers, not its controller loop.
spec = importlib.util.spec_from_file_location('role_proof', Path(__file__).with_name('role-reversed-replication-proof.py'))
proof = importlib.util.module_from_spec(spec)
sys.modules[spec.name] = proof
spec.loader.exec_module(proof)

PREFIX = 'miazcore.shared-host-replication-'
SOURCES = {'candidate_sha', 'versions.json', 'commands.json', 'turns.json', 'capture.png',
           'capture.json', 'pair-a/sidecar.json', 'pair-b/sidecar.json'}
SUBJECTS = SOURCES | {'machine-provenance.json'}
BUNDLE = SUBJECTS | {'manual-attestation.json', 'report.md', 'manifest.json'}
ATTEMPT_FILES = SUBJECTS | {'attempt.json', 'machine-summary.json', 'diagnostics.json'}
CHECKS = {'distinct_pair_windows_and_local_identities', 'remote_marker_guid_and_presence_readability',
          'observer_observed_then_rendered_projection', 'heading_and_pose_source_distinction',
          'scripted_projection_snap_readability', 'clean_logout_removal_readability', 'camera_focus_controls_remain_local_only'}
DEFERRALS = ['Windows runtime', 'LAN and cross-host operation', 'simultaneous movement',
             'peer crash and reconnect', 'persistence', 'multiple remote avatars', 'terrain and gameplay']
HEADER_KEYS = {'schema', 'attempt_id', 'candidate_sha', 'realm', 'commands', 'deferrals', 'result'}
SHA = re.compile(r'[0-9a-f]{64}')
ID = re.compile(r'(\d{8}T\d{6}Z)-([0-9a-f]{12})')
SENSITIVE = re.compile(r'password|credential|secret|cipher|session[_ -]?(?:key|material|token)|account|raw.?frame|raw.?packet|auth(?:entication)?[_ -]?proof',re.I)
BLOB = re.compile(r'[A-Za-z0-9+/]{64,}={0,2}|%[0-9a-f]{2}|&#(?:x[0-9a-f]+|[0-9]+);|(?:\\x[0-9a-f]{2}){8,}',re.I)
PATH_TEXT = re.compile(r'[/\\]|https?://|file://')


class Invalid(RuntimeError):
    """Only redacted categories escape the trust boundary."""


def require(condition, category='invalid-evidence'):
    if not condition: raise Invalid(category)


def closed(value, keys):
    require(isinstance(value,dict) and set(value)==set(keys),'schema')
    return value


def record(root, name, keys, schema=None):
    value = load(root / name)
    closed(value,keys)
    if schema: require(value['schema']==schema,'schema')
    return value


def load(path):
    def pairs(items):
        value = {}
        for key, item in items:
            require(key not in value,'duplicate-json-key')
            value[key] = item
        return value
    require(path.stat().st_size <= 4_000_000,'oversized-json')
    value = json.loads(path.read_text(encoding='utf-8'),object_pairs_hook=pairs,
                      parse_constant=lambda _: (_ for _ in ()).throw(Invalid('non-finite-json')))
    redacted(value)
    return value


def redacted(value, key='', hash_table=False):
    if isinstance(value,dict):
        for name, nested in value.items():
            require(not SENSITIVE.search(name),'redaction')
            redacted(nested,name,key in {'subject_files','attestation_subject_files','files'})
    elif isinstance(value,list):
        for nested in value: redacted(nested,key)
    elif isinstance(value,str):
        require(not SENSITIVE.search(value) and not any(ord(c)<32 for c in value),'redaction')
        hash_field = key in {'image_identity','pair_digest','capture_sha256','manifest_header_sha256','manifest_files_sha256','subject_files_sha256'} or hash_table
        if hash_field: require(SHA.fullmatch(value) is not None,'hash')
        else:
            require(not BLOB.search(value) and not PATH_TEXT.search(value),'redaction')
            if key=='notes': require(re.search(r'\b[0-9a-f]{8,}\b',value,re.I) is None,'encoded-material')
            for token in re.findall(r'[A-Za-z0-9+_=-]{4,}',value):
                try:
                    decoded = base64.b64decode(token+'='*(-len(token)%4),altchars=b'-_',validate=True).decode('utf-8')
                except (binascii.Error,UnicodeDecodeError): continue
                require(not SENSITIVE.search(decoded) and not PATH_TEXT.search(decoded),'encoded-material')
                if len(token)>=12:
                    require(not decoded or not all(c.isprintable() or c.isspace() for c in decoded),'encoded-material')


def table_digest(value):
    return hashlib.sha256(json.dumps(value,sort_keys=True).encode()).hexdigest()


def tree(root, expected):
    require(root.is_dir() and not root.is_symlink(),'tree')
    require(root.stat().st_mode & 0o222 == 0,'mutable-source')
    found = set()
    for path in root.rglob('*'):
        relative = path.relative_to(root).as_posix()
        info = path.lstat()
        require(not stat.S_ISLNK(info.st_mode),'symlink')
        require(info.st_mode & 0o222 == 0,'mutable-source')
        if stat.S_ISDIR(info.st_mode): require(relative in {'pair-a','pair-b'},'extra-directory')
        else:
            require(stat.S_ISREG(info.st_mode) and info.st_nlink==1,'non-independent-file')
            found.add(relative)
    require(found==expected,'file-set')


def hashes(root, names):
    return {name:proof.sha256(root / name) for name in sorted(names)}


def identity(root, value):
    candidate = (root / 'candidate_sha').read_text(encoding='utf-8')
    require(re.fullmatch(r'[0-9a-f]{40}\n',candidate) is not None,'candidate')
    candidate = candidate.strip()
    match = ID.fullmatch(value['attempt_id']) if isinstance(value['attempt_id'],str) else None
    require(match is not None and match[2]==candidate[:12] and value['candidate_sha']==candidate,'binding')
    datetime.strptime(match[1],'%Y%m%dT%H%M%SZ')
    return candidate,value['attempt_id']


def integer(value):
    require(type(value) is int and value>=0,'number')
    return value


def validate_sources(root):
    provenance = record(root,'machine-provenance.json',
        {'schema','attempt_id','candidate_sha','realm','machine_result','subject_files','subject_files_sha256'},PREFIX+'machine-provenance.v1')
    for name in sorted(SOURCES-{'candidate_sha','capture.png'}): load(root / name)
    candidate, attempt_id = identity(root,provenance)
    require(provenance['machine_result']=='PASS','machine-failed')
    require(provenance['subject_files']==hashes(root,SOURCES),'source-hash')
    require(provenance['subject_files_sha256']==table_digest(provenance['subject_files']),'subject-digest')
    versions = record(root,'versions.json',{'schema','candidate_sha','host','rust','realm','fixtures'},PREFIX+'versions.v1')
    closed(versions['host'],{'os'}); closed(versions['realm'],{'image_identity','topology'}); closed(versions['fixtures'],{'pair_digest'})
    require(versions['candidate_sha']==candidate and versions['host']['os'] in proof.CAPTURE_HOSTS,'versions')
    require(isinstance(versions['rust'],str) and re.fullmatch(r'rustc [0-9][A-Za-z0-9. ()-]{1,100}',versions['rust']) is not None,'versions')
    require(versions['realm']==provenance['realm'] and versions['realm']['topology']==['127.0.0.1:3724','127.0.0.1:8085'],'realm')
    ledger = record(root,'commands.json',{'schema','commands'},PREFIX+'commands.v1')['commands']
    expected = [('pair-a',1,'perform-role-turn'),('pair-b',1,'perform-role-turn'),('pair-a',2,'show-projection-snap'),
                ('pair-a',3,'idle'),('pair-b',2,'request-clean-shutdown'),('pair-a',4,'request-clean-shutdown')]
    require(isinstance(ledger,list) and len(ledger)==len(expected),'commands')
    times = []
    for row, required in zip(ledger,expected):
        closed(row,{'profile','revision','command','watermark_ns','acknowledged'})
        require(type(row['revision']) is int and (row['profile'],row['revision'],row['command'])==required and row['acknowledged'] is True,'commands')
        times.append(integer(row['watermark_ns']))
    require(times==sorted(set(times)),'command-order')
    sides = {}
    for profile in proof.PROFILES:
        load(root / profile / 'sidecar.json')  # strict JSON/redaction before the reused structural reader
        side = proof.read_sidecar(root / profile / 'sidecar.json',profile,attempt_id)
        terminal = side['terminal']
        # v1 records current phase, not a historical latch: Offline is no longer
        # MovementReady. The sealed PASS provenance follows the ready/review gates.
        require(side['movement_ready'] is False and terminal['state']=='offline' and terminal['failure_category'] is None,'terminal')
        require(side['guid'] is not None and side['entry_anchor'] is not None,'identity')
        require(type(terminal['acknowledged_revision']) is int and terminal['acknowledged_revision']==(4 if profile=='pair-a' else 2)
                and terminal['command_result']=='request-clean-shutdown' and terminal['projection_snap_acknowledged'] is (profile=='pair-a'),'terminal')
        require(0<len(side['events'])<=4096,'event-count')
        for event in side['events']:
            require(type(event['sequence']) is int and event['sequence']>0,'sequence')
            if event['kind']=='movement-submitted':
                require(event['remote'] is None and event['submitted'] is not None,'pose-source')
            else:
                require(event['remote'] is not None and event['submitted'] is None,'pose-source')
                remote = event['remote']
                require(remote['fault_category'] is None and event['kind']!='remote-faulted','remote-fault')
                require((remote['realm_observed_pose'] is None)==(event['kind']=='remote-removed'),'pose-source')
        sides[profile] = side
    require(sides['pair-a']['guid']!=sides['pair-b']['guid'],'guid-collision')
    for profile, other in [('pair-a','pair-b'),('pair-b','pair-a')]: proof.validate_remote_lifecycle(sides[profile],sides[other]['guid'])
    turns = record(root,'turns.json',{'schema','attempt_id','turns'},PREFIX+'turns.v1')
    require(turns['attempt_id']==attempt_id and isinstance(turns['turns'],list) and len(turns['turns'])==2,'turns')
    for index,(turn,mover,observer) in enumerate(zip(turns['turns'],proof.PROFILES,reversed(proof.PROFILES))):
        closed(turn,{'mover','observer','revision','created_sequence','watermark_ns','first_observed_ns','terminal_observed_ns',
                     'first_sequence','terminal_sequence','submitted_pose','realm_observed_pose','removal'})
        require((turn['mover'],turn['observer'])==(mover,observer) and type(turn['revision']) is int and turn['revision']==1,'turn-binding')
        for key in {'revision','created_sequence','watermark_ns','first_observed_ns','terminal_observed_ns','first_sequence','terminal_sequence'}: integer(turn[key])
        require(turn['watermark_ns']==ledger[index]['watermark_ns'],'turn-watermark')
        require(0<=turn['first_observed_ns']-turn['watermark_ns']<=proof.FIRST_UPDATE_NS
                and turn['first_observed_ns']<=turn['terminal_observed_ns']<=turn['watermark_ns']+proof.STOP_UPDATE_NS,'turn-deadline')
        require(turn['created_sequence']<turn['first_sequence']<turn['terminal_sequence'],'lifecycle-order')
        observed = {row['sequence']:row for row in sides[observer]['events']}
        for key, kind in [('created_sequence','remote-created'),('first_sequence','remote-updated'),('terminal_sequence','remote-updated')]:
            event = observed.get(turn[key])
            require(event is not None and event['kind']==kind and event['remote']['guid']==sides[mover]['guid'],'event-reference')
        require(observed[turn['terminal_sequence']]['remote']['realm_observed_pose']==turn['realm_observed_pose'],'observed-pose')
        proof.valid_pose(turn['submitted_pose']); proof.valid_pose(turn['realm_observed_pose'])
        submission_events = [row for row in sides[mover]['events'] if row['submitted']]
        submissions = [row['submitted'] for row in submission_events]
        stops = [row for row in submissions if row['stopped']]
        require(len(stops)==1 and stops[0]=={'pose':turn['submitted_pose'],'stopped':True} and submissions[-1]==stops[0],'stopped-submission')
        if index==0:
            require(submission_events[-1]['sequence']<turns['turns'][1]['first_sequence'],'out-of-turn-submission')
        else:
            require(submission_events[0]['sequence']>turns['turns'][0]['terminal_sequence'],'out-of-turn-submission')
        anchor, submitted = sides[mover]['entry_anchor'],turn['submitted_pose']
        require(2<=proof.distance(anchor,submitted)<=4 and submitted['elevation']==anchor['elevation'],'move-envelope')
        de,dn = submitted['east']-anchor['east'],submitted['north']-anchor['north']
        require(abs(math.sin(submitted['orientation'])*dn-math.cos(submitted['orientation'])*de)<=0.01
                and math.sin(submitted['orientation'])*de+math.cos(submitted['orientation'])*dn>0,'heading')
        require(proof.distance(submitted,turn['realm_observed_pose'])<=0.25,'pose-tolerance')
        if index==0: require(turn['removal'] is None,'removal')
        else:
            removal = closed(turn['removal'],{'acknowledged_ns','observed_ns','sequence'})
            for value in removal.values(): integer(value)
            require(removal['acknowledged_ns']>=ledger[4]['watermark_ns'] and
                    0<=removal['observed_ns']-removal['acknowledged_ns']<=proof.REMOVAL_NS and
                    removal['sequence']>turn['terminal_sequence'],'removal-deadline')
            event = observed.get(removal['sequence'])
            require(event is not None and event['kind']=='remote-removed' and event['remote']['guid']==sides[mover]['guid'],'removal-reference')
    require(turns['turns'][0]['terminal_observed_ns']<turns['turns'][1]['watermark_ns'],'serial-turns')
    capture = record(root,'capture.json',{'schema','attempt_id','candidate_sha','capture_sha256','backend','timestamp','windows','dimensions'},PREFIX+'capture.v1')
    require(capture['candidate_sha']==candidate and capture['attempt_id']==attempt_id and capture['backend']==proof.CAPTURE_HOSTS[versions['host']['os']][0]
            and capture['capture_sha256']==proof.sha256(root / 'capture.png'),'capture-binding')
    require(isinstance(capture['timestamp'],str) and re.fullmatch(r'\d{4}-\d{2}-\d{2}T\d{2}:\d{2}:\d{2}Z',capture['timestamp']) is not None,'timestamp')
    datetime.strptime(capture['timestamp'],'%Y-%m-%dT%H:%M:%SZ')
    closed(capture['dimensions'],{'width','height'})
    width,height = integer(capture['dimensions']['width']),integer(capture['dimensions']['height'])
    require(2048<=width<=8192 and 720<=height<=4096,'dimensions')
    require(isinstance(capture['windows'],list) and len(capture['windows'])==2,'windows')
    for window, profile in zip(capture['windows'],proof.PROFILES):
        closed(window,{'profile','pid','window_id','title'})
        require(window['profile']==profile and window['title']==proof.TITLES[profile] and integer(window['pid'])>0 and integer(window['window_id'])>0,'window-identity')
    require(len({row['pid'] for row in capture['windows']})==2 and len({row['window_id'] for row in capture['windows']})==2,'window-collision')
    import struct
    png = root / 'capture.png'
    require(png.stat().st_size<=64_000_000 and png.read_bytes()[:8]==b'\x89PNG\r\n\x1a\n','capture-png')
    require(struct.unpack('>II',png.read_bytes()[16:24])==(width,height),'dimensions')
    # The adapter composes equal-size native Pair windows; validate each half.
    require(width%2==0,'dimensions')
    result = subprocess.run([sys.executable,str(Path(__file__).with_name('validate-compositor-png.py')),str(png),str(width//2)],
                            stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=60)
    require(result.returncode==0,'capture-pixels')
    return provenance,ledger


def header(provenance):
    return dict(schema=PREFIX+'evidence.v1',attempt_id=provenance['attempt_id'],candidate_sha=provenance['candidate_sha'],
                realm=provenance['realm'],commands={'role-reversed-replication-proof':0,'manual':0},deferrals=DEFERRALS,result='PASS')


def description(root, provenance):
    return dict(schema=PREFIX+'manual-attestation.v1',attempt_id=provenance['attempt_id'],candidate_sha=provenance['candidate_sha'],
        capture_sha256=proof.sha256(root / 'capture.png'),manifest_header_sha256=table_digest(header(provenance)),
        manifest_files_sha256=table_digest(hashes(root,SUBJECTS)),checks={name:'FAIL' for name in sorted(CHECKS)},result='FAIL',notes='')


def manual_valid(value, expected):
    closed(value,expected.keys())
    for key in set(expected)-{'checks','result','notes'}: require(value[key]==expected[key],'attestation-binding')
    closed(value['checks'],CHECKS)
    require(value['result']=='PASS' and all(value['checks'][key]=='PASS' for key in CHECKS),'manual-failed')
    require(isinstance(value['notes'],str) and len(value['notes'])<=512,'notes')


def report(root, provenance):
    host = load(root / 'versions.json')['host']['os']
    system = {'darwin':'macOS','linux':'Linux'}[host]
    return (f"# Role-reversed Replication Proof: PASS\n\nCandidate: {provenance['candidate_sha']}\n"
            f"Attempt: {provenance['attempt_id']}\n\n"
            f"Two independent {system} clients; serial Realm-observed replication in both directions.\n"
            "Stopped Submitted Poses match observer-side World-Update evidence within 0.25 m.\n"
            "First and terminal updates satisfy 331 ms and 508 ms; clean removal satisfies 19760 ms.\n"
            f"Controlled {proof.CAPTURE_HOSTS[host][0]} Pair capture and all seven human checks: PASS.\n"
            "Machine provenance was issued after final Realm health passed and child cleanup completed.\n\n"
            "Deferred: " + '; '.join(DEFERRALS) + '.\n')


def validate(root):
    tree(root,BUNDLE)
    manual = load(root / 'manual-attestation.json')
    report_text = (root / 'report.md').read_text(encoding='utf-8')
    for line in report_text.splitlines(): redacted(line)
    provenance,_ = validate_sources(root)
    require(root.name==provenance['attempt_id'] or root.name.startswith('.curation-'),'bundle-id')
    manifest = record(root,'manifest.json',HEADER_KEYS | {'attestation_subject_files','files'},PREFIX+'evidence.v1')
    closed(manifest['commands'],{'role-reversed-replication-proof','manual'})
    require(all(type(code) is int and code==0 for code in manifest['commands'].values()),'command-exit')
    require({key:manifest[key] for key in HEADER_KEYS}==header(provenance),'manifest-header')
    require(manifest['attestation_subject_files']==hashes(root,SUBJECTS),'manifest-subjects')
    require(manifest['files']==hashes(root,BUNDLE-{'manifest.json'}),'manifest-files')
    manual_valid(manual,description(root,provenance))
    require(report_text==report(root,provenance),'report')
    return provenance


def machine(root):
    tree(root,ATTEMPT_FILES)
    provenance,_ = validate_sources(root)
    require(root.name==provenance['attempt_id'],'attempt-id')
    attempt = record(root,'attempt.json',{'schema','attempt_id','candidate_sha','started_utc','machine_result'},'miazcore.machine-attempt.v1')
    require(attempt==dict(schema='miazcore.machine-attempt.v1',attempt_id=provenance['attempt_id'],candidate_sha=provenance['candidate_sha'],
                         started_utc=provenance['attempt_id'].split('-')[0],machine_result='PASS'),'attempt')
    summary = record(root,'machine-summary.json',{'schema','attempt_id','machine_result','terminal_phase','cleanup','final_realm_health'},'miazcore.machine-summary.v1')
    require(summary==dict(schema='miazcore.machine-summary.v1',attempt_id=provenance['attempt_id'],machine_result='PASS',
                         terminal_phase='final-realm-health',cleanup='reaped',final_realm_health='passed'),'health-cleanup')
    diagnostics = record(root,'diagnostics.json',{'schema','attempt_id','diagnostics'},'miazcore.machine-diagnostics.v1')
    require(diagnostics['attempt_id']==provenance['attempt_id'] and diagnostics['diagnostics']==[],'diagnostics')
    return provenance


def write_json(path,value):
    with path.open('x',encoding='utf-8') as file: file.write(json.dumps(value,indent=2,sort_keys=True)+'\n')
    path.chmod(0o600)


def private_root(path):
    path.mkdir(parents=True,mode=0o700,exist_ok=True)
    require(path.is_dir() and not path.is_symlink() and path.stat().st_uid==os.getuid(),'output-root')
    path.chmod(0o700)


def discard(root):
    for path in root.rglob('*'):
        if not path.is_symlink() and (path.is_dir() or path.stat().st_nlink==1):
            path.chmod(0o700 if path.is_dir() else 0o600)
    root.chmod(0o700)
    shutil.rmtree(root)


def publish(source,target):
    # Never replace even an empty directory.
    libc = ctypes.CDLL(None,use_errno=True)
    old, new = ctypes.c_char_p(os.fsencode(source)), ctypes.c_char_p(os.fsencode(target))
    if sys.platform=='darwin':
        status = libc.renamex_np(old,new,ctypes.c_uint(0x4))  # RENAME_EXCL
    elif sys.platform=='linux':
        cwd = ctypes.c_int(-100)  # AT_FDCWD
        status = libc.renameat2(cwd,old,cwd,new,ctypes.c_uint(0x1))  # RENAME_NOREPLACE
    else:
        raise Invalid('platform')
    require(status==0,'exclusive-publication')


def failure(output,attempt_id,candidate,category):
    require(ID.fullmatch(attempt_id) is not None,'failure-id')
    directory = output / 'finalization-failures'
    private_root(output); private_root(directory)
    target = directory / attempt_id
    try: target.mkdir(mode=0o700)
    except FileExistsError: return  # create-once; never overwrite a prior failure
    write_json(target / 'finalization-failure.json',dict(schema=PREFIX+'finalization-failure.v1',attempt_id=attempt_id,
        candidate_sha=candidate,category=category,result='FAIL'))
    proof.seal_attempt(target)


def curate(source,manual,output):
    temporary = claim = published = None
    attempt_id = source.name
    candidate = '0'*40
    # Validate separate ownership roots before creating anything. The canonical
    # common artifacts parent may contain attempts, bundles and failures.
    for destination in (output / 'bundles',output / 'finalization-failures'):
        require(not destination.resolve().is_relative_to(source.resolve()) and
                not source.resolve().is_relative_to(destination.resolve()),'overlapping-roots')
    try:
        require(ID.fullmatch(attempt_id) is not None,'attempt-id')
        marker = source / 'candidate_sha'
        if marker.is_file() and not marker.is_symlink() and marker.stat().st_size==41:
            value = marker.read_text(encoding='utf-8').strip()
            if re.fullmatch(r'[0-9a-f]{40}',value): candidate = value
        private_root(output)
        bundles = output / 'bundles'; private_root(bundles)
        require(not (bundles / attempt_id).exists() and not (bundles / attempt_id).is_symlink(),'duplicate-bundle')
        require(not (output / 'finalization-failures' / attempt_id).exists(),'prior-finalization-failure')
        claim_path = bundles / ('.'+attempt_id+'.lock')
        claim_path.mkdir(mode=0o700)
        claim = claim_path
        provenance = machine(source)
        candidate = provenance['candidate_sha']
        source_hashes = hashes(source,ATTEMPT_FILES)
        require(manual.is_file() and not manual.is_symlink() and manual.stat().st_nlink==1,'manual-file')
        attestation_bytes = manual.read_bytes()
        attestation = load(manual)
        require(manual.read_bytes()==attestation_bytes,'manual-changed')
        manual_valid(attestation,description(source,provenance))
        temporary = Path(tempfile.mkdtemp(prefix='.curation-',dir=bundles))
        for profile in proof.PROFILES: (temporary / profile).mkdir(mode=0o700)
        for name in sorted(SUBJECTS):
            shutil.copyfile(source / name,temporary / name)
            (temporary / name).chmod(0o600)
        for name in sorted(SUBJECTS-{'candidate_sha','capture.png'}): load(temporary / name)
        require(hashes(temporary,SUBJECTS)==hashes(source,SUBJECTS),'copy-hash')
        (temporary / 'manual-attestation.json').write_bytes(attestation_bytes)
        (temporary / 'manual-attestation.json').chmod(0o600)
        (temporary / 'report.md').write_text(report(temporary,provenance),encoding='utf-8')
        (temporary / 'report.md').chmod(0o600)
        manifest = header(provenance) | dict(attestation_subject_files=hashes(temporary,SUBJECTS),files=hashes(temporary,BUNDLE-{'manifest.json'}))
        manifest_tmp = temporary / '.manifest.tmp'
        write_json(manifest_tmp,manifest)
        manifest_tmp.rename(temporary / 'manifest.json')
        proof.seal_attempt(temporary)
        machine(source)
        require(hashes(source,ATTEMPT_FILES)==source_hashes,'source-changed')
        require(not (output / 'finalization-failures' / attempt_id).exists(),'prior-finalization-failure')
        require(not (bundles / attempt_id).exists() and not (bundles / attempt_id).is_symlink(),'duplicate-bundle')
        result = subprocess.run([sys.executable,str(Path(__file__).resolve()),'validate',str(temporary)],capture_output=True,timeout=90)
        require(result.returncode==0,'fresh-validation')
        tree(temporary,BUNDLE)
        require(hashes(temporary,BUNDLE-{'manifest.json'})==manifest['files'],'target-changed')
        require(not (output / 'finalization-failures' / attempt_id).exists(),'prior-finalization-failure')
        published = (bundles / attempt_id,temporary.stat().st_ino)
        publish(temporary,published[0])
        temporary = None
        result = subprocess.run([sys.executable,str(Path(__file__).resolve()),'validate',str(published[0])],capture_output=True,timeout=90)
        require(result.returncode==0,'published-validation')
        tree(source,ATTEMPT_FILES)
        require(hashes(source,ATTEMPT_FILES)==source_hashes,'source-changed')
        require(not (output / 'finalization-failures' / attempt_id).exists(),'prior-finalization-failure')
        return bundles / attempt_id
    except (Invalid,proof.ProofFailure,OSError,ValueError,TypeError,KeyError,IndexError,subprocess.SubprocessError) as error:
        category = str(error) if isinstance(error,Invalid) else 'invalid-evidence'
        if temporary is not None: discard(temporary)
        if published is not None and published[0].exists() and published[0].lstat().st_ino==published[1]: discard(published[0])
        failure(output,attempt_id,candidate,category)
        raise Invalid(category) from None
    finally:
        if claim is not None and claim.is_dir(): claim.rmdir()


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    sub = parser.add_subparsers(dest='mode',required=True)
    for name in ('describe','validate','curate'):
        command = sub.add_parser(name)
        command.add_argument('source',type=Path)
        if name=='curate':
            command.add_argument('--manual-attestation',type=Path,required=True)
            command.add_argument('--output-root',type=Path,default=Path(__file__).resolve().parent.parent / 'artifacts/shared-host-replication')
    args = parser.parse_args()
    try:
        if args.mode=='describe': print(json.dumps(description(args.source,machine(args.source)),indent=2,sort_keys=True))
        elif args.mode=='validate': validate(args.source); print('Final Evidence Bundle: PASS')
        else: print(curate(args.source,args.manual_attestation,args.output_root))
        return 0
    except (Invalid,proof.ProofFailure,OSError,ValueError,TypeError,KeyError,IndexError,subprocess.SubprocessError):
        print('Replication evidence rejected; no new PASS bundle published.',file=sys.stderr)
        return 1


if __name__=='__main__': sys.exit(main())
