"""Review passive localization evidence; never initialize, route or engage."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from truth_contract import validate_frame
from truth_goal import rotate


def review(data):
    topics = data.get('topics', {})
    states = {}
    for name, value in topics.items():
        if not name.startswith('/api/'):
            continue
        sample = value.get('last_sample', value.get('sample', {}))
        constants = data.get('state_constants', {}).get(name, {})
        number = sample.get('state')
        states[name] = {'sample': sample, 'constants': constants,
                        'labels': [key for key, val in constants.items() if val == number],
                        'last_received_monotonic': value.get('last_monotonic')}
    localization = states.get('/api/localization/initialization_state', {})
    initialized = 'INITIALIZED' in localization.get('labels', [])
    odometry = topics.get('/localization/kinematic_state', {})
    latest = odometry.get('last_sample', odometry.get('sample', {}))
    pose = latest.get('pose', {})
    pose = pose.get('pose', pose)
    q = pose.get('orientation', {})
    position = pose.get('position', {})
    valid_pose = (all(type(q.get(a)) in (int, float) and math.isfinite(q[a]) for a in 'xyzw')
                  and abs(sum(q[a]**2 for a in 'xyzw')-1) < 0.002
                  and all(type(position.get(a)) in (int, float) and math.isfinite(position[a]) for a in 'xyz')
                  and latest.get('header', {}).get('frame_id', '').strip('/') == 'map'
                  and latest.get('child_frame_id', '').strip('/') == 'base_link')
    edges = {}
    for name in ('/tf_static', '/tf'):
        value = topics.get(name, {})
        edges.update(value.get('edges', {}))
        for sample in (value.get('sample', {}), value.get('last_sample', {})):
            for transform in sample.get('transforms', []):
                key = transform['header']['frame_id'].strip('/') + ' -> ' + transform['child_frame_id'].strip('/')
                edges[key] = transform
    graph = {}
    for key in edges:
        parent, child = key.split(' -> ')
        graph.setdefault(parent, set()).add(child)
        graph.setdefault(child, set()).add(parent)
    seen, pending = set(), ['map']
    while pending:
        frame = pending.pop()
        if frame in seen:
            continue
        seen.add(frame)
        pending.extend(graph.get(frame, set())-seen)
    connected = 'base_link' in seen
    blockers = []
    if not initialized:
        blockers.append('INITIALIZED localization state not observed with matching message constants')
    if not valid_pose:
        blockers.append('Valid localization kinematic pose not observed')
    if not connected:
        blockers.append('map-to-base_link connection not observed in retained TF samples')
    truth_comparison = None
    try:
        truth_value = topics.get('/driveguard/ground_truth', {})
        truth = json.loads(truth_value.get('last_sample', truth_value.get('sample', {}))['data'])
        validate_frame(truth)
        if truth.get('base_link_mapping_qualified') is not True or truth.get('qualification_case') != 'normal':
            raise ValueError('Normal mapped truth unavailable')
        if valid_pose:
            offset = rotate(truth['orientation'], [truth['base_link_offset_body_m'][a] for a in 'xyz'])
            error = math.sqrt(sum((position[a]-truth['position_m'][a]-offset[i])**2 for i, a in enumerate('xyz')))
            dot = abs(sum(q[a]*truth['orientation'][a] for a in 'xyzw'))
            angle = 2*math.acos(min(1.0, dot))
            stamp = latest['header']['stamp']
            skew = abs(stamp['sec']+stamp['nanosec']/1e9-truth['stamp_sec']-truth['stamp_nanosec']/1e9)
            truth_comparison = {'position_error_m': error, 'rotation_error_rad': angle, 'stamp_skew_s': skew,
                                'within_readiness_limits': error <= 1 and angle <= 0.2 and skew <= 0.5}
            if not truth_comparison['within_readiness_limits']:
                blockers.append('Localization pose does not agree with contemporaneous independent truth')
    except (KeyError, ValueError, TypeError):
        blockers.append('Contemporaneous normal-mode mapped truth not retained/valid')
    return {'status': 'reviewed', 'localization_ready': not blockers, 'blockers': blockers,
            'truth_comparison': truth_comparison,
            'readiness_limits': {'position_error_m': 1.0, 'rotation_error_rad': 0.2, 'stamp_skew_s': 0.5},
            'states': states, 'kinematic_sample': latest, 'retained_tf_edges': edges,
            'route_requested': False, 'engage_requested': False,
            'scope': 'Passive sampled state/pose/TF evidence only; not sustained timing, route or engagement readiness'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-directory', type=Path, required=True)
    args = parser.parse_args()
    source = args.run_directory/'p104-interfaces.json'
    result = review(json.loads(source.read_text()))
    result['inputs'] = []
    for path in (source, Path(__file__).resolve(), Path(__file__).with_name('truth_goal.py'), Path(__file__).with_name('truth_contract.py')):
        result['inputs'].append({'path': str(path.resolve()), 'sha256': hashlib.sha256(path.read_bytes()).hexdigest()})
        if path != source:
            (args.run_directory/path.name).write_bytes(path.read_bytes())
    (args.run_directory/'review_localization_readiness.py').write_bytes(Path(__file__).read_bytes())
    (args.run_directory/'localization-readiness.json').write_text(json.dumps(result, indent=2))
    print('LOCALIZATION READY:', result['localization_ready'])
    for name, value in result['states'].items():
        print(name, value['labels'], value['sample'])
    for blocker in result['blockers']:
        print('BLOCKER:', blocker)
    print('Retained TF edges:', len(result['retained_tf_edges']))


if __name__ == '__main__':
    main()
