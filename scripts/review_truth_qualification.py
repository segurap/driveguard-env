"""Adjudicate opt-in Unity rigidbody fixtures; does not certify an Autoware baseline."""
import argparse
import hashlib
import json
import math
from pathlib import Path

from truth_contract import StreamOrder, collision_state
from truth_goal import GoalContract, GoalTracker, rotate


def stamp(frame):
    return frame['stamp_sec'] + frame['stamp_nanosec'] / 1e9


def review(data):
    frames = data['frames']
    order = StreamOrder()
    for frame in frames:
        order.accept(frame)
    cases = {name: [f for f in frames if f.get('qualification_case') == name]
             for name in ('stationary', 'straight', 'turn', 'teleport', 'rewind', 'contact', 'clear', 'complete')}
    checks = {'capture_passed': data.get('status') == 'passed',
              'all_cases_observed': all(len(group) >= 3 for group in cases.values())}
    metrics = {'case_samples': {k: len(v) for k, v in cases.items()}}
    metrics['max_receive_gap_seconds'] = max((b['received_monotonic']-a['received_monotonic'] for a, b in zip(frames, frames[1:])), default=0)
    checks['observation_gap_within_0_5_seconds'] = metrics['max_receive_gap_seconds'] <= 0.5
    if not checks['all_cases_observed']:
        return {'status': 'failed', 'checks': checks, 'metrics': metrics, 'truth_qualified': False}
    moving = cases['straight']
    expected = [0.0]*3
    for a, b in zip(moving, moving[1:]):
        va = rotate(a['orientation'], [a['linear_velocity_body_mps'][axis] for axis in 'xyz'])
        vb = rotate(b['orientation'], [b['linear_velocity_body_mps'][axis] for axis in 'xyz'])
        for i in range(3):
            expected[i] += (va[i]+vb[i])/2 * (stamp(b)-stamp(a))
    measured = [moving[-1]['position_m'][axis]-moving[0]['position_m'][axis] for axis in 'xyz']
    error = math.sqrt(sum((a-b)**2 for a, b in zip(measured, expected)))
    distance = math.sqrt(sum(v*v for v in measured))
    metrics.update(displacement_m=distance, velocity_integral_error_m=error)
    checks['motion_and_speed_consistent'] = distance > 2 and error < 0.1
    turn = cases['turn']
    def yaw(frame):
        q = frame['orientation']
        return math.atan2(2*(q['w']*q['z']+q['x']*q['y']), 1-2*(q['y']**2+q['z']**2))
    delta = math.atan2(math.sin(yaw(turn[-1])-yaw(turn[0])), math.cos(yaw(turn[-1])-yaw(turn[0])))
    omega_integral = sum((a['angular_velocity_body_radps']['z']+b['angular_velocity_body_radps']['z'])/2
                         * (stamp(b)-stamp(a)) for a, b in zip(turn, turn[1:]))
    metrics.update(turn_yaw_rad=delta, integrated_yaw_rad=omega_integral)
    checks['angular_sign_and_scale_consistent'] = abs(delta) > 0.2 and abs(delta-omega_integral) < 0.05
    offsets = [f.get('base_link_offset_body_m') for f in frames]
    checks['runtime_marker_offset_matches'] = all(isinstance(v, dict) and abs(v['x']) < 1e-4 and abs(v['y']) < 1e-4
                                                  and abs(v['z']-0.04) < 1e-4 for v in offsets)
    checks['teleport_generation_changes'] = cases['teleport'][0]['epoch'] > turn[-1]['epoch']
    checks['backward_timestamp_starts_epoch'] = (cases['rewind'][0]['epoch'] > cases['teleport'][-1]['epoch']
                                                 and stamp(cases['rewind'][0]) < stamp(cases['teleport'][-1]))
    checks['supported_body_query_complete'] = all(f.get('contact_query_complete') is True for f in frames)
    checks['runtime_mapping_gate_available'] = all(f.get('base_link_mapping_qualified') is True for f in frames)
    checks['runtime_collision_gate_available'] = all(f.get('collision_truth_qualified') is True for f in frames)
    checks['stationary_no_body_contacts'] = all(f['active_contact_count'] == 0 and not f.get('collision_seen_in_epoch')
                                               for f in cases['stationary'])
    checks['controlled_overlap_observed'] = any(any('DriveGuardQualificationContact' in c['object_path'] for c in f['contacts'])
                                               for f in cases['contact'])
    checks['clear_after_removal'] = all(f['active_contact_count'] == 0 for f in cases['clear'][2:])
    checks['collision_latched_after_separation'] = all(f.get('collision_seen_in_epoch') is True for f in cases['clear'])
    checks['collision_contract_preserves_impact'] = all(collision_state(f) is True for f in cases['clear'])
    stopped = cases['clear'] + cases['complete']
    first = stopped[0]
    offset = rotate(first['orientation'], [first['base_link_offset_body_m'][axis] for axis in 'xyz'])
    goal = GoalContract(*(first['position_m'][axis]+offset[i] for i, axis in enumerate('xyz')), yaw(first))
    tracker = GoalTracker(goal)
    checks['live_fixture_stopped_goal_dwell'] = any(tracker.observe(frame) for frame in stopped)
    metrics['fixture_goal_contract'] = vars(goal)
    return {'status': 'passed' if all(checks.values()) else 'failed', 'checks': checks, 'metrics': metrics,
            'truth_qualified': False, 'scoring_ready': False,
            'scope': 'Actual ego rigidbody in isolated airborne fixture; not road dynamics, live clock rewind, route or Autoware TF qualification.'}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-directory', required=True, type=Path)
    args = parser.parse_args()
    path = args.run_directory / 'topics.json'
    data = json.loads(path.read_text())
    if data.get('mode') != 'p105_physics_qualification_capture':
        parser.error('Expected qualification fixture capture')
    result = review(data)
    result['inputs'] = []
    for source in (path, Path(__file__).resolve(), Path(__file__).with_name('truth_contract.py'), Path(__file__).with_name('truth_goal.py')):
        raw = source.read_bytes()
        if source != path:
            (args.run_directory / source.name).write_bytes(raw)
        result['inputs'].append({'path': str(source.resolve()), 'sha256': hashlib.sha256(raw).hexdigest()})
    (args.run_directory / 'qualification-review.json').write_text(json.dumps(result, indent=2))
    print(json.dumps(result, indent=2))
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
