"""Verify the recorded P1-04 interface capture; never certify driving/scoring readiness."""
import argparse
import hashlib
import json
from pathlib import Path
import tarfile

from timestamp_trace import analyze_session, read_trace


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--run-directory', required=True, type=Path)
    parser.add_argument('--payload-directory', required=True, type=Path)
    args = parser.parse_args()
    directory = args.run_directory

    def load(name):
        return json.loads((directory / name).read_text(encoding='utf-8-sig'))

    report, startup, bridge, interfaces = [load(n) for n in
        ('report.json', 'startup.json', 'bridge.json', 'p104-interfaces.json')]
    payload = json.loads((args.payload_directory / 'topics.json').read_text())
    qualification = load('tensorrt-qualification/qualification.json')
    camera = bridge['camera_isolation']
    checks = {}

    def require(name, value):
        checks[name] = bool(value)
        if not value:
            raise RuntimeError('P1-04 capture check failed: ' + name)

    require('integrated_stage_passed', report['status'] == 'passed' and startup['status'] == 'startup_observed')
    require('owned_stack_stopped', startup['remaining_owned_pids'] == [] and report['player_stopped_by_check'])
    require('camera_exit_within_original_limit', camera['exitcode'] == 0 and not camera['grace_exceeded']
            and not camera['forced_termination'] and camera['close_elapsed_seconds'] <= 2)
    require('cloud_layout_verified', startup['pointcloud_overlay_verified']
            and startup['filtered_cloud']['valid_nonempty_count'] >= 3
            and startup['filtered_cloud']['invalid_layout_count'] == 0)
    require('topic_qos_capture', startup['runtime_interfaces']['status'] == 'captured'
            and len(startup['runtime_interfaces']['topics']) >= 50)
    require('nested_api_capture', not interfaces['errors'] and len(interfaces['api_services']) >= 27
            and 'autoware_adapi_v1_msgs/msg/ResponseStatus' in interfaces['schemas'])
    for name in ('/api/localization/initialize', '/api/routing/set_route_points', '/api/routing/clear_route',
                 '/api/operation_mode/change_to_stop', '/api/operation_mode/change_to_autonomous'):
        require('service:' + name, name in interfaces['api_services'])
    require('effective_sim_time', len(interfaces['use_sim_time']) >= 3
            and all(value is True for value in interfaces['use_sim_time'].values()))
    clock = interfaces['topics']['/clock']
    require('clock_advancement_characterized', clock['last_stamp_ns'] > clock['first_stamp_ns']
            and clock['backward_stamps'] == 0)
    require('sample_frames_captured', all(interfaces['topics'][name]['sample']['header']['frame_id'] for name in
            ('/sensing/imu/tamagawa/imu_raw', '/sensing/imu/imu_data',
             '/sensing/vehicle_velocity_converter/twist_with_covariance', '/sensing/gnss/pose')))
    metadata = payload['payload_metadata']
    require('image_and_extended_cloud_metadata', payload['status'] == 'passed' and len(metadata) == 3
            and metadata['/sensing/camera/traffic_light/image_raw']['encoding'] == 'bgr8'
            and len(metadata['/sensing/lidar/top/pointcloud_raw_ex']['fields']) == 10)
    require('inference_and_rebuild_checks', qualification['status'] == 'passed'
            and qualification['original_inputs_unchanged'])
    with tarfile.open(directory / 'used-inputs.tgz') as archive:
        require('exact_runtime_inputs_archived', all(
            hashlib.sha256(archive.extractfile(name).read()).hexdigest() == digest
            for name, digest in report['input_sha256'].items()))
    timing = analyze_session(directory, observer_filename='p104-timestamps.jsonl',
                             observer_stage='p104_dedicated', output_filename='p104-timing.json')
    require('comparable_dedicated_trace', timing['status'] == 'analyzed')
    imu = '/sensing/imu/tamagawa/imu_raw'
    require('dedicated_payload_identity', timing['topics'][imu]['observer_rows_not_uniquely_matched'] == 0
            and timing['topics'][imu]['uniquely_matched_samples'] > 100)
    _, _, main_rows, _ = read_trace(directory / 'observer-timestamps.jsonl')
    times = [row['received_monotonic'] for row in main_rows if row['topic'] == imu]
    start, end = max(zip(times, times[1:]), key=lambda pair: pair[1] - pair[0])
    counts = {}
    for name in ('bridge-timestamps.jsonl', 'p104-timestamps.jsonl'):
        _, _, rows, _ = read_trace(directory / name)
        counts[name] = sum(row['topic'] == imu and start < row['received_monotonic'] < end for row in rows)
    require('supervisor_gap_localized', all(counts.values()))
    result = {'status': 'interface_capture_complete', 'checks': checks,
              'scope': 'P1-04 contract capture only; P1-05 truth and P1-06 baseline remain unqualified',
              'supervisor_gap': {'start': start, 'end': end, 'seconds': end - start, 'independent_samples': counts},
              'dedicated_imu_max_gap_seconds': interfaces['topics'][imu]['max_gap_seconds'],
              'scoring_ready': False, 'baseline_ready': False,
              'limitations': ['No advertised simulator pause/reset API; live UI pause/resume untested',
                              'Receive gaps can exceed the unchanged 0.5-second scenario limit',
                              'GNSS orientation is invalid zero quaternion; independent truth is P1-05',
                              'Localization, manual route/engage/abort outcomes and zero-bypass fault relay unqualified']}
    (directory / 'p104-review.json').write_text(json.dumps(result, indent=2))
    print('P1-04 INTERFACE CAPTURE COMPLETE: ' + str(directory / 'p104-review.json'))
    print('Driving and fault scoring remain unqualified; see retained limitations.')


if __name__ == '__main__':
    main()
