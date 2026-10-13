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
