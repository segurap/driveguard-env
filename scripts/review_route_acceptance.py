"""Freeze and independently review a bounded P1-06 route-acceptance capture."""
import argparse
import hashlib
import json
import math
from pathlib import Path


def sha256(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def review(report):
    candidate = report['candidate']['candidate']
    observed = report['observed']
    topics = observed['topics']
    constants = observed['state_constants']
    route = topics['/api/routing/route']['last_sample']['data'][-1]
    goal = route['goal']
    expected = candidate['goal']
    position_error = math.sqrt(sum((goal['position'][axis] - expected[axis]) ** 2 for axis in 'xyz'))
    expected_q = (0.0, 0.0, math.sin(expected['yaw'] / 2), math.cos(expected['yaw'] / 2))
    actual_q = tuple(goal['orientation'][axis] for axis in 'xyzw')
    dot = min(1.0, abs(sum(a * b for a, b in zip(actual_q, expected_q))))
    orientation_error = 2 * math.acos(dot)
    preferred = [segment['preferred']['id'] for segment in route['segments']]
    set_value = constants['/api/routing/state']['SET']
    checks = {
        'worker_reported_route_accepted': report.get('status') == 'route_accepted',
        'exactly_one_route_intent_recorded': report.get('route_requested') is True,
        'engagement_disabled': report.get('engage_requested') is False,
        'service_succeeded': report.get('response', {}).get('status', {}).get('success') is True,
        'routing_state_is_set': topics['/api/routing/state']['last_sample']['state'] == set_value,
        'goal_position_within_0_1_m': position_error <= 0.1,
        'goal_orientation_within_0_01_rad': orientation_error <= 0.01,
        'candidate_lanelet_is_preferred': str(candidate['lanelet_id']) in {str(value) for value in preferred},
        'goal_modification_disabled': report['request']['option']['allow_goal_modification'] is False,
        'no_waypoints_added': report['request']['waypoints'] == [],
    }
    return {
        'status': 'passed' if all(checks.values()) else 'failed',
        'scope': 'Route acceptance only; no engagement, driving, timing-health or route completion claim',
        'checks': checks,
        'measurements': {
            'goal_position_error_m': position_error,
            'goal_orientation_error_rad': orientation_error,
            'preferred_lanelet_ids': preferred,
            'requested_goal': expected,
            'published_goal': goal,
        },
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run', required=True, type=Path)
    args = parser.parse_args()
    source = args.run / 'route-acceptance.json'
    result = review(json.loads(source.read_text()))
    result['inputs'] = [{'path': str(source), 'sha256': sha256(source)}]
    output = args.run / 'accepted-route-review.json'
    output.write_text(json.dumps(result, indent=2))
    print(f"P1-06 ROUTE REVIEW: {result['status']}; {output}")
    return 0 if result['status'] == 'passed' else 1


if __name__ == '__main__':
    raise SystemExit(main())
