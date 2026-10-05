#!/usr/bin/env python3
"""Exercise finalization through fresh CLI processes, never a live Realm."""
import hashlib
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import sys
import tempfile
import unittest
import zlib

CLI = Path(__file__).with_name('validate-shared-host-replication-evidence.py')
CANDIDATE = 'a' * 40
ATTEMPT = '20261005T120000Z-' + CANDIDATE[:12]
SOURCES = {'candidate_sha', 'versions.json', 'commands.json', 'turns.json',
           'capture.png', 'capture.json', 'pair-a/sidecar.json', 'pair-b/sidecar.json'}


def write_json(path, value):
    path.write_text(json.dumps(value, indent=2, sort_keys=True) + '\n')


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def png(path,row):
    chunk = lambda kind,data:struct.pack('>I',len(data))+kind+data+struct.pack('>I',zlib.crc32(kind+data))
    path.write_bytes(b'\x89PNG\r\n\x1a\n'+chunk(b'IHDR',struct.pack('>IIBBBBB',2048,720,8,2,0,0,0))
                     +chunk(b'IDAT',zlib.compress(row*720,0))+chunk(b'IEND',b''))


def fixture(root):
    root.mkdir()
    (root / 'candidate_sha').write_text(CANDIDATE + '\n')
    schema = lambda name: 'miazcore.shared-host-replication-' + name + '.v1'
    pose = lambda east: dict(map_id=0, east=east, north=0, elevation=0, orientation=1.5707963267948966)
    guids = {'pair-a': '0000000000000002', 'pair-b': '0000000000000003'}
    for profile, other, anchor in [('pair-a', 'pair-b', 0), ('pair-b', 'pair-a', 3)]:
        (root / profile).mkdir()
        remote = lambda sequence, kind, east: dict(sequence=sequence, kind=kind,
            remote=dict(guid=guids[other], realm_observed_pose=None if east is None else pose(east), fault_category=None), submitted=None)
        events = [remote(1, 'remote-created', 3 if profile == 'pair-a' else 0),
                  remote(2, 'remote-updated', 4 if profile == 'pair-a' else 1),
                  remote(3, 'remote-updated', 6 if profile == 'pair-a' else 3),
                  dict(sequence=4, kind='movement-submitted', remote=None, submitted=dict(pose=pose(anchor + 3), stopped=True))]
        if profile == 'pair-a':
            events = [events[0],events[3],events[1],events[2]]
            for sequence,event in enumerate(events,1):event['sequence']=sequence
            events.append(remote(5, 'remote-removed', None))
        write_json(root / profile / 'sidecar.json', dict(schema=schema('sidecar'), attempt_id=ATTEMPT,
            profile=profile, guid=guids[profile], entry_anchor=pose(anchor), movement_ready=False, events=events,
            terminal=dict(state='offline', failure_category=None, acknowledged_revision=4 if profile == 'pair-a' else 2,
                          command_result='request-clean-shutdown', projection_snap_acknowledged=profile == 'pair-a')))
    commands = [('pair-a', 1, 'perform-role-turn', 1000000000), ('pair-b', 1, 'perform-role-turn', 2000000000),
                ('pair-a', 2, 'show-projection-snap', 3000000000), ('pair-a', 3, 'idle', 4000000000),
                ('pair-b', 2, 'request-clean-shutdown', 5000000000), ('pair-a', 4, 'request-clean-shutdown', 7000000000)]
    write_json(root / 'commands.json', dict(schema=schema('commands'), commands=[dict(profile=p, revision=r,
        command=c, watermark_ns=t, acknowledged=True) for p, r, c, t in commands]))
    turns = []
    for mover, observer, start, end in [('pair-a', 'pair-b', 1000000000, 3), ('pair-b', 'pair-a', 2000000000, 6)]:
        turns.append(dict(mover=mover, observer=observer, revision=1, created_sequence=1, first_sequence=2 if mover=='pair-a' else 3,
            terminal_sequence=3 if mover=='pair-a' else 4, watermark_ns=start, first_observed_ns=start+100000000,
            terminal_observed_ns=start+400000000, submitted_pose=pose(end), realm_observed_pose=pose(end),
            removal=None if mover == 'pair-a' else dict(acknowledged_ns=5000000000, observed_ns=6000000000, sequence=5)))
    write_json(root / 'turns.json', dict(schema=schema('turns'), attempt_id=ATTEMPT, turns=turns))
    png(root / 'capture.png',b'\0'+b'\x40\x80\x80'*2048)
    write_json(root / 'capture.json', dict(schema=schema('capture'), attempt_id=ATTEMPT, candidate_sha=CANDIDATE,
        backend='ScreenCaptureKit', timestamp='2026-10-05T12:00:05Z', capture_sha256=digest(root / 'capture.png'),
        dimensions=dict(width=2048,height=720), windows=[dict(profile=p,pid=i,window_id=i,title='Miazcore — Diagnostic World — PAIR '+letter)
        for p,i,letter in [('pair-a',1,'A'),('pair-b',2,'B')]]))
    realm = dict(image_identity='b'*64, topology=['127.0.0.1:3724','127.0.0.1:8085'])
    write_json(root / 'versions.json',dict(schema=schema('versions'),candidate_sha=CANDIDATE,host=dict(os='darwin'),
        rust='rustc 1.97.1',realm=realm,fixtures=dict(pair_digest='c'*64)))
    write_json(root / 'attempt.json',dict(schema='miazcore.machine-attempt.v1',attempt_id=ATTEMPT,
        candidate_sha=CANDIDATE,started_utc='20261005T120000Z',machine_result='PASS'))
    write_json(root / 'machine-summary.json',dict(schema='miazcore.machine-summary.v1',attempt_id=ATTEMPT,
        machine_result='PASS',terminal_phase='final-realm-health',cleanup='reaped',final_realm_health='passed'))
    write_json(root / 'diagnostics.json',dict(schema='miazcore.machine-diagnostics.v1',attempt_id=ATTEMPT,diagnostics=[]))
    rebind(root, realm)


def rebind(root, realm=None):
    realm = realm or json.loads((root / 'versions.json').read_text())['realm']
    table = {name:digest(root / name) for name in sorted(SOURCES)}
    if (root / 'machine-provenance.json').exists(): (root / 'machine-provenance.json').chmod(0o600)
    write_json(root / 'machine-provenance.json',dict(schema='miazcore.shared-host-replication-machine-provenance.v1',
        attempt_id=ATTEMPT,candidate_sha=CANDIDATE,realm=realm,machine_result='PASS',subject_files=table,
        subject_files_sha256=hashlib.sha256(json.dumps(table,sort_keys=True).encode()).hexdigest()))
    for path in root.rglob('*'): path.chmod(0o500 if path.is_dir() else 0o400)
    root.chmod(0o500)


class Curation(unittest.TestCase):
    def setUp(self):
        self.temp = Path(tempfile.mkdtemp()).resolve()
        self.source = self.temp / ATTEMPT
        fixture(self.source)
        self.output = self.temp / 'evidence'
        self.manual = self.temp / 'manual.json'

    def tearDown(self):
        for path in self.temp.rglob('*'):
            if not path.is_symlink(): path.chmod(0o700 if path.is_dir() else 0o600)
        shutil.rmtree(self.temp)

    def cli(self,*args,env=None):
        return subprocess.run([sys.executable,str(CLI),*map(str,args)],capture_output=True,text=True,env=env)

    def attestation(self):
        result = self.cli('describe',self.source)
        self.assertEqual(result.returncode,0,result.stderr)
        record = json.loads(result.stdout)
        self.assertEqual(record['manifest_header_sha256'],'cbead6bddacc3d7c8ec58ab60009e6327eedda38b481bd03d1d205344162af9d')
        record['checks'] = {key:'PASS' for key in record['checks']}
        record['result'] = 'PASS'
        record['notes'] = 'All required visual and local control checks reviewed.'
        write_json(self.manual,record)

    def test_curate_then_fresh_process_validate(self):
        self.attestation()
        result = self.cli('curate',self.source,'--manual-attestation',self.manual,'--output-root',self.output)
        self.assertEqual(result.returncode,0,result.stderr)
        bundle = self.output / 'bundles' / ATTEMPT
        self.assertEqual(self.cli('validate',bundle).returncode,0)
        expected = SOURCES | {'machine-provenance.json','manual-attestation.json','report.md','manifest.json'}
        self.assertEqual({str(p.relative_to(bundle)) for p in bundle.rglob('*') if p.is_file()},expected)
        self.assertTrue(all((bundle / p).read_bytes()==(self.source / p).read_bytes() for p in SOURCES))

    def snapshot(self, root):
        return {str(p.relative_to(root)):(p.lstat().st_mode,p.read_bytes() if p.is_file() else None)
                for p in root.rglob('*') if not p.is_symlink()}

    def reject(self,source_invalid=False):
        if source_invalid:self.assertNotEqual(self.cli('describe',self.source).returncode,0,'invalid machine source was accepted')
        before = self.snapshot(self.source)
        result = self.cli('curate',self.source,'--manual-attestation',self.manual,'--output-root',self.output)
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(before,self.snapshot(self.source),'curation mutated its source')
        self.assertFalse((self.output / 'bundles' / ATTEMPT).exists())
        failure = self.output / 'finalization-failures' / ATTEMPT
        self.assertEqual({p.name for p in failure.iterdir()},{'finalization-failure.json'})
        record = json.loads((failure / 'finalization-failure.json').read_text())
        self.assertEqual(set(record),{'schema','attempt_id','candidate_sha','category','result'})
        self.assertEqual(record['result'],'FAIL')
        self.assertNotIn('super-sensitive',json.dumps(record))
        self.assertFalse(list((self.output / 'bundles').glob('.curation-*')))
        first = self.snapshot(failure)
        self.assertNotEqual(self.cli('curate',self.source,'--manual-attestation',self.manual,'--output-root',self.output).returncode,0)
        self.assertEqual(first,self.snapshot(failure),'failure record overwritten')

    def change(self,name,edit,rebind_hashes=True):
        self.source.chmod(0o700)
        path = self.source / name
        path.chmod(0o600)
        value = json.loads(path.read_text())
        edit(value)
        write_json(path,value)
        if rebind_hashes: rebind(self.source)
        else:
            path.chmod(0o400); self.source.chmod(0o500)

    def test_manual_binding_and_redaction_matrix(self):
        self.attestation()
        good = json.loads(self.manual.read_text())
        mutations = [
            lambda v:v.update(attempt_id='20261005T120001Z-'+CANDIDATE[:12]),
            lambda v:v.update(candidate_sha='d'*40), lambda v:v.update(capture_sha256='d'*64),
            lambda v:v.update(manifest_header_sha256='d'*64),lambda v:v.update(manifest_files_sha256='d'*64),
            lambda v:v.update(result='FAIL'),lambda v:v['checks'].pop('heading_and_pose_source_distinction'),
            lambda v:v['checks'].update(camera_focus_controls_remain_local_only='FAIL'),
            lambda v:v['checks'].update(extra='PASS'),lambda v:v.update(extra='unknown'),
            lambda v:v.update(notes='password super-sensitive'),lambda v:v.update(notes='/Users/private/value'),
            lambda v:v.update(notes='A'*100),lambda v:v.update(notes='%41'*64),lambda v:v.update(notes='account super-sensitive')]
        for index,edit in enumerate(mutations):
            with self.subTest(index=index):
                self.output = self.temp / f'bad-manual-{index}'
                value = json.loads(json.dumps(good));edit(value);write_json(self.manual,value)
                self.reject()

    def test_structural_source_rejection_matrix(self):
        self.attestation()
        original = self.source
        for kind in ('missing','extra-file','extra-dir','symlink','hardlink','mutable-file','mutable-dir','wrong-hash','duplicate-json'):
            with self.subTest(kind=kind):
                parent = self.temp / kind;parent.mkdir()
                self.source = parent / ATTEMPT;shutil.copytree(original,self.source)
                self.source.chmod(0o700)
                target = self.source / 'versions.json'
                if kind=='missing':target.unlink()
                elif kind=='extra-file':(self.source / 'command.json').write_text('{}');(self.source / 'command.json').chmod(0o400)
                elif kind=='extra-dir':(self.source / 'runtime').mkdir(mode=0o500)
                elif kind in ('symlink','hardlink'):
                    target.unlink()
                    if kind=='symlink':target.symlink_to(original / 'versions.json')
                    else:os.link(original / 'versions.json',target)
                elif kind=='mutable-file':target.chmod(0o600)
                elif kind=='mutable-dir':(self.source / 'pair-a').chmod(0o700)
                elif kind in ('wrong-hash','duplicate-json'):
                    target.chmod(0o600)
                    text = target.read_text()
                    target.write_text(text+' ' if kind=='wrong-hash' else text.replace('"rust":','"rust":"rustc 0", "rust":'))
                    target.chmod(0o400)
                self.source.chmod(0o500)
                self.output = self.temp / ('output-'+kind)
                self.reject(source_invalid=True)
                if kind=='hardlink':
                    self.source.chmod(0o700)
                    target.unlink()
        self.source = original

    def test_semantic_and_provenance_rejection_matrix(self):
        self.attestation()
        original = self.source
        cases = [
            ('machine-summary.json',lambda v:v.update(final_realm_health='failed')),
            ('machine-summary.json',lambda v:v.update(cleanup='failed')),
            ('attempt.json',lambda v:v.update(machine_result='FAIL')),
            ('diagnostics.json',lambda v:v['diagnostics'].append({'phase':'child','category':'super-sensitive'})),
            ('versions.json',lambda v:v['realm'].update(topology=['0.0.0.0:3724','127.0.0.1:8085'])),
            ('versions.json',lambda v:v.update(unknown='value')),
            ('commands.json',lambda v:v['commands'][1].update(revision=0)),
            ('commands.json',lambda v:v['commands'][0].update(acknowledged=False)),
            ('turns.json',lambda v:v['turns'][0].update(terminal_observed_ns=1508000001)),
            ('turns.json',lambda v:v['turns'][0].update(first_observed_ns=1331000001)),
            ('turns.json',lambda v:v['turns'][1]['removal'].update(observed_ns=24760000001)),
            ('turns.json',lambda v:v['turns'][0].update(terminal_sequence=2)),
            ('turns.json',lambda v:v['turns'][0].update(mover='pair-b')),
            ('turns.json',lambda v:v['turns'][0]['realm_observed_pose'].update(map_id=1)),
            ('turns.json',lambda v:v['turns'][0]['submitted_pose'].update(east=1)),
            ('pair-a/sidecar.json',lambda v:v.update(guid='0000000000000003')),
            ('pair-a/sidecar.json',lambda v:v['events'][0]['remote'].update(guid='0000000000000009')),
            ('pair-a/sidecar.json',lambda v:v['events'][0].update(kind='remote-faulted')),
            ('pair-a/sidecar.json',lambda v:v['events'][0]['remote'].update(rendered_pose=v['entry_anchor'])),
            ('pair-a/sidecar.json',lambda v:v['events'][1].update(sequence=1)),
            ('pair-a/sidecar.json',lambda v:v['entry_anchor'].update(east=float('nan'))),
            ('pair-a/sidecar.json',lambda v:v['entry_anchor'].update(map_id=True)),
            ('capture.json',lambda v:v['windows'][1].update(pid=1)),
            ('capture.json',lambda v:v['windows'][1].update(window_id=1)),
            ('capture.json',lambda v:v['windows'][0].update(title='wrong')),
            ('capture.json',lambda v:v.update(capture_sha256='d'*64)),
            ('capture.json',lambda v:v.update(attempt_id='other')),
            ('capture.json',lambda v:v['dimensions'].update(width=2046)),
        ]
        for index,(name,edit) in enumerate(cases):
            with self.subTest(index=index,name=name):
                parent = self.temp / f'semantic-{index}';parent.mkdir()
                self.source = parent / ATTEMPT;shutil.copytree(original,self.source)
                self.change(name,edit)
                self.output = self.temp / f'output-semantic-{index}'
                self.reject(source_invalid=True)
        self.source = original

    def test_provenance_cycle_rejected(self):
        self.attestation()
        self.change('machine-provenance.json',lambda v:v['subject_files'].update({'machine-provenance.json':'d'*64}),False)
        self.reject(source_invalid=True)

    def test_black_half_capture_rejected_even_with_rebound_hashes(self):
        self.attestation()
        self.source.chmod(0o700)
        image = self.source / 'capture.png';image.chmod(0o600)
        row = b'\0'+b'\0\0\0'*1024+b'\x40\x80\x80'*1024
        png(image,row)
        self.change('capture.json',lambda v:v.update(capture_sha256=digest(image)))
        self.reject(source_invalid=True)

    def test_short_encoded_notes_and_embedded_paths_rejected(self):
        self.attestation()
        good = json.loads(self.manual.read_text())
        for index,note in enumerate(('cGFzc3dvcmQgc3VwZXItc2Vuc2l0aXZl','Inspect(/Users/private/value)',
                                     'Inspect C:/private/value','session_token super-sensitive','aGVsbG8gd29ybGQ=',
                                     'c2VjcmV0','L3RtcC94','%73%65%63%72%65%74','%2Ftmp%2Fx',
                                     '736563726574','&#115;&#101;&#99;&#114;&#101;&#116;')):
            with self.subTest(note=note):
                self.output = self.temp / f'encoded-{index}'
                value=dict(good,notes=note);write_json(self.manual,value)
                self.reject()

    def test_out_of_turn_submission_rejected_with_valid_provenance(self):
        self.attestation()
        def reorder(value):
            value['events'] = [value['events'][0],value['events'][2],value['events'][3],value['events'][1],value['events'][4]]
            for sequence,event in enumerate(value['events'],1):event['sequence']=sequence
        self.change('pair-a/sidecar.json',reorder)
        self.change('turns.json',lambda v:v['turns'][1].update(first_sequence=2,terminal_sequence=3))
        self.reject(source_invalid=True)

    def test_fresh_validator_rejects_manifest_tampering_and_cycles(self):
        self.attestation()
        self.assertEqual(self.cli('curate',self.source,'--manual-attestation',self.manual,'--output-root',self.output).returncode,0)
        original = self.output / 'bundles' / ATTEMPT
        cases = [('extra-file',None),('extra-directory',None),('symlink',None),('hardlink',None),
                 ('mutable',None),('missing',None),('report',None),
                 ('manifest',lambda v:v['files'].update({'manifest.json':'d'*64})),
                 ('manifest',lambda v:v['attestation_subject_files'].update({'manual-attestation.json':'d'*64})),
                 ('manifest',lambda v:v.update(result='FAIL')),
                 ('manifest',lambda v:v['commands'].update(manual=False)),
                 ('manifest',lambda v:v.update(unknown='value'))]
        for index,(kind,edit) in enumerate(cases):
            with self.subTest(index=index):
                parent = self.temp / f'bundle-{index}';parent.mkdir()
                bundle = parent / ATTEMPT;shutil.copytree(original,bundle);bundle.chmod(0o700)
                if kind=='extra-file':(bundle / 'diagnostics.json').write_text('{}');(bundle / 'diagnostics.json').chmod(0o400)
                elif kind=='extra-directory':(bundle / 'runtime').mkdir(mode=0o500)
                elif kind=='mutable':(bundle / 'commands.json').chmod(0o600)
                elif kind=='missing':(bundle / 'capture.json').unlink()
                elif kind in ('symlink','hardlink'):
                    target = bundle / 'capture.json';target.unlink()
                    if kind=='symlink':target.symlink_to(original / 'capture.json')
                    else:os.link(original / 'capture.json',target)
                elif kind=='report':
                    path=bundle / 'report.md';path.chmod(0o600);path.write_text('PASS password super-sensitive');path.chmod(0o400)
                else:
                    path=bundle / 'manifest.json';path.chmod(0o600);value=json.loads(path.read_text());edit(value);write_json(path,value);path.chmod(0o400)
                bundle.chmod(0o500)
                self.assertNotEqual(self.cli('validate',bundle).returncode,0)
                if kind=='hardlink':bundle.chmod(0o700);target.unlink()

    def test_existing_bundle_and_claim_are_not_overwritten(self):
        self.attestation()
        self.assertEqual(self.cli('curate',self.source,'--manual-attestation',self.manual,'--output-root',self.output).returncode,0)
        bundle = self.output / 'bundles' / ATTEMPT
        before = self.snapshot(bundle)
        self.assertNotEqual(self.cli('curate',self.source,'--manual-attestation',self.manual,'--output-root',self.output).returncode,0)
        self.assertEqual(before,self.snapshot(bundle))
        self.assertEqual(self.cli('validate',bundle).returncode,0)
        other = self.temp / 'claimed'
        (other / 'bundles').mkdir(parents=True,mode=0o700);other.chmod(0o700)
        claim = other / 'bundles' / ('.'+ATTEMPT+'.lock');claim.mkdir()
        self.assertNotEqual(self.cli('curate',self.source,'--manual-attestation',self.manual,'--output-root',other).returncode,0)
        self.assertTrue(claim.exists(),'another finalizer claim removed')

    def test_copy_corruption_during_external_pixel_check_never_publishes(self):
        self.attestation()
        shim = self.temp / 'bin';shim.mkdir()
        helper = shim / 'sips'
        helper.write_text('#!'+sys.executable+'\n'+
            "import pathlib,subprocess,sys\n"
            "image=pathlib.Path(sys.argv[4])\n"
            "result=subprocess.run(['/usr/bin/sips',*sys.argv[1:]])\n"
            "if image.parent.name.startswith('.curation-'):\n"
            " p=image.parent/'versions.json';p.chmod(0o600);p.write_bytes(p.read_bytes()+b' ');p.chmod(0o400)\n"
            "sys.exit(result.returncode)\n")
        helper.chmod(0o700)
        before = self.snapshot(self.source)
        result = self.cli('curate',self.source,'--manual-attestation',self.manual,'--output-root',self.output,
                          env={**os.environ,'PATH':str(shim)+os.pathsep+os.environ['PATH']})
        self.assertNotEqual(result.returncode,0)
        self.assertEqual(before,self.snapshot(self.source))
        self.assertFalse((self.output / 'bundles' / ATTEMPT).exists())
        self.assertFalse(list((self.output / 'bundles').glob('.curation-*')))
        self.assertEqual(json.loads((self.output / 'finalization-failures' / ATTEMPT / 'finalization-failure.json').read_text())['result'],'FAIL')

    def test_publication_races_are_fail_closed(self):
        self.attestation()
        before = self.snapshot(self.source)
        for mode in ('empty-destination','published-corruption','concurrent-failure'):
            with self.subTest(mode=mode):
                self.output = self.temp / mode
                shim = self.temp / ('bin-'+mode);shim.mkdir()
                helper = shim / 'sips'
                code = ("if image.parent.name.startswith('.curation-'):\n"
                        f" (image.parent.parent/{ATTEMPT!r}).mkdir()\n" if mode=='empty-destination' else
                        "if image.parent.parent.name=='bundles' and not image.parent.name.startswith('.'):\n"
                        " p=image.parent/'versions.json';p.chmod(0o600);p.write_bytes(p.read_bytes()+b' ');p.chmod(0o400)\n")
                if mode=='concurrent-failure':
                    command = [sys.executable,str(CLI),'curate',str(self.source),'--manual-attestation',str(self.manual),'--output-root',str(self.output)]
                    code = "if image.parent.name.startswith('.curation-'):\n"+f" subprocess.run({command!r},stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)\n"
                helper.write_text('#!'+sys.executable+'\n'+
                    "import pathlib,subprocess,sys\nimage=pathlib.Path(sys.argv[4])\n"
                    "result=subprocess.run(['/usr/bin/sips',*sys.argv[1:]])\n"+code+"sys.exit(result.returncode)\n")
                helper.chmod(0o700)
                result = self.cli('curate',self.source,'--manual-attestation',self.manual,'--output-root',self.output,
                                  env={**os.environ,'PATH':str(shim)+os.pathsep+os.environ['PATH']})
                self.assertNotEqual(result.returncode,0)
                self.assertEqual(before,self.snapshot(self.source))
                target = self.output / 'bundles' / ATTEMPT
                if mode=='empty-destination':
                    self.assertTrue(target.is_dir(),'foreign empty destination replaced or removed')
                    self.assertEqual(list(target.iterdir()),[])
                else:self.assertFalse(target.exists(),'corrupted owned publication survived failure')
                self.assertFalse(list((self.output / 'bundles').glob('.curation-*')))
                self.assertTrue((self.output / 'finalization-failures' / ATTEMPT / 'finalization-failure.json').is_file())

    def test_overlapping_root_never_changes_sealed_attempt(self):
        self.attestation()
        before = self.snapshot(self.source)
        mode = self.source.stat().st_mode
        self.assertNotEqual(self.cli('curate',self.source,'--manual-attestation',self.manual,'--output-root',self.source).returncode,0)
        self.assertEqual(before,self.snapshot(self.source))
        self.assertEqual(mode,self.source.stat().st_mode)




if __name__ == '__main__': unittest.main()
