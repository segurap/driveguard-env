"""Read installed AWSIM calibration and compare named scene marker transforms.

Source/configuration comparison only: no Autoware launch, movement, or TF claim.
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
import math
from pathlib import Path
import re
import subprocess

import yaml

from audit_truth_frame_mapping import reference, vector


def rpy_quaternion(roll, pitch, yaw):
    cr, cp, cy = (math.cos(a / 2) for a in (roll, pitch, yaw))
    sr, sp, sy = (math.sin(a / 2) for a in (roll, pitch, yaw))
    return [sr * cp * cy - cr * sp * sy, cr * sp * cy + sr * cp * sy,
            cr * cp * sy - sr * sp * cy, cr * cp * cy + sr * sp * sy]


def compare(scene, calibrations):
    blocks = {m[2]: (m[1], m[3]) for m in re.finditer(
        r'^--- !u!(\d+) &(\d+)\n(.*?)(?=^--- |\Z)', scene, re.M | re.S)}
    transforms = {}
    for key, (kind, text) in blocks.items():
        if kind != '4':
            continue
        obj = blocks[reference(text, 'm_GameObject')][1]
        name = re.search(r'^  m_Name: (.*)$', obj, re.M)[1]
        transforms.setdefault(name, []).append((key, text))
    rows = []
    for parent, child in [('base_link', 'sensor_kit_base_link'), ('sensor_kit_base_link', 'gnss_link'),
                          ('sensor_kit_base_link', 'tamagawa/imu_link')]:
        if len(transforms.get(parent, [])) != 1 or len(transforms.get(child, [])) != 1:
            raise ValueError('Ambiguous/missing scene marker: ' + child)
        parent_id, _ = transforms[parent][0]
        _, text = transforms[child][0]
        if reference(text, 'm_Father') != parent_id:
            raise ValueError('Expected direct marker relationship: ' + child)
        if any(abs(v - 1) > 1e-8 for v in vector(text, 'm_LocalScale').values()):
            raise ValueError('Nonunit marker scale')
        p, q = vector(text, 'm_LocalPosition'), vector(text, 'm_LocalRotation')
        actual_p = [p['z'], -p['x'], p['y']]
        actual_q = [-q['z'], q['x'], -q['y'], q['w']]
        expected = calibrations[parent][child]
        expected_p = [expected[a] for a in 'xyz']
        expected_q = rpy_quaternion(*(expected[a] for a in ('roll', 'pitch', 'yaw')))
        dot = abs(sum(a * b for a, b in zip(actual_q, expected_q))) / math.sqrt(sum(a*a for a in actual_q))
        angle = 2 * math.acos(min(1.0, dot))
        distance = math.sqrt(sum((a-b)**2 for a, b in zip(actual_p, expected_p)))
        rows.append({'parent': parent, 'child': child, 'scene_position_ros_m': actual_p,
                     'config_position_ros_m': expected_p, 'translation_error_m': distance,
                     'rotation_error_rad': angle, 'marker_matches_config': distance < 1e-5 and angle < 1e-4})
        if child == 'tamagawa/imu_link':
            egos = [text for kind, text in blocks.values() if kind == '114' and '_imuSensor:' in text and '_vehicleRigidbody:' in text]
            if len(egos) != 1:
                raise ValueError('Ambiguous ego IMU binding')
            component = blocks[reference(egos[0], '_imuSensor')][1]
            obj = reference(component, 'm_GameObject')
            actual = [text for kind, text in blocks.values() if kind == '4' and reference(text, 'm_GameObject') == obj]
            if len(actual) != 1 or reference(actual[0], 'm_Father') != transforms[child][0][0]:
                raise ValueError('Unexpected IMU component hierarchy')
            cq = vector(actual[0], 'm_LocalRotation')
            cp = vector(actual[0], 'm_LocalPosition')
            if any(abs(v) > 1e-8 for v in cp.values()) or abs(actual_q[3]-1) > 1e-8:
                raise ValueError('IMU composition requires additional nonidentity marker transform')
            effective = [-cq['z'], cq['x'], -cq['y'], cq['w']]
            effective_dot = abs(sum(a*b for a, b in zip(effective, expected_q))) / math.sqrt(sum(a*a for a in effective))
            error = 2*math.acos(min(1.0, effective_dot))
            rows[-1].update(effective_sensor_component_rotation_ros_xyzw=effective,
                            effective_sensor_component_rotation_error_rad=error,
                            effective_sensor_component_matches_config=distance < 1e-5 and error < 1e-4)
    return rows


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--config-snapshot', type=Path, help='Reuse retained configuration without accessing WSL')
    args = parser.parse_args()
    root = Path(__file__).resolve().parents[1]
    output = root / 'artifacts/phase1' / ('sensor-extrinsics-audit-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    output.mkdir(parents=True)
    base = '/home/dev/autoware/install/awsim_sensor_kit_description/share/awsim_sensor_kit_description'
    code = ('import json,pathlib; p=pathlib.Path(' + repr(base) + '); '
            'print(json.dumps({str(f.relative_to(p)):f.read_text() for f in p.rglob("*") '
            'if f.is_file() and f.suffix in (".yaml",".xacro")}))')
    command = ['wsl.exe', '-d', 'Ubuntu-22.04', '-u', 'root', '--exec', 'docker', 'exec',
               'driveguard-dev', 'python3', '-c', code]
    if args.config_snapshot:
        files = {str(p.relative_to(args.config_snapshot)).replace('\\', '/'): p.read_text(encoding='utf-8')
                 for p in args.config_snapshot.rglob('*') if p.is_file() and p.suffix in ('.yaml', '.xacro')}
        print('EXTRINSICS: reusing retained configuration:', args.config_snapshot, flush=True)
    else:
        print('EXTRINSICS: reading installed awsim_sensor_kit_description (no stack launch)', flush=True)
        result = subprocess.run(command, capture_output=True, text=True, check=True, timeout=60)
        files = json.loads(result.stdout)
    inputs = []
    for name, text in files.items():
        target = output / name
        target.parent.mkdir(parents=True, exist_ok=True)
        target.write_bytes(text.encode())
        inputs.append({'container_path': base + '/' + name, 'snapshot': name,
                       'sha256': hashlib.sha256(target.read_bytes()).hexdigest()})
    calibration = {}
    for name in ('sensors_calibration.yaml', 'sensor_kit_calibration.yaml'):
        calibration.update(yaml.safe_load(files['config/' + name]))
    scene = root / 'artifacts/AWSIM/Assets/Awsim/Scenes/AutowareSimulationURPDemo.unity'
    rows = compare(scene.read_text(encoding='utf-8'), calibration)
    for source in (scene, Path(__file__).resolve(), root / 'scripts/audit_truth_frame_mapping.py',
                   root / 'scripts/launch/autoware_windows_tcp.sh'):
        data = source.read_bytes()
        (output / source.name).write_bytes(data)
        inputs.append({'path': str(source), 'snapshot': source.name, 'sha256': hashlib.sha256(data).hexdigest()})
    report = {'status': 'comparison_completed', 'comparisons': rows, 'inputs': inputs,
              'config_snapshot_origin': str(args.config_snapshot) if args.config_snapshot else 'container read',
              'comparison_tolerances': {'translation_m': 1e-5, 'rotation_rad': 1e-4},
              'scope': 'Installed default package configuration versus named Unity markers. No live TF sampled.',
              'base_link_mapping_qualified': False, 'scoring_ready': False}
    (output / 'review.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    for row in rows:
        print(f"{row['parent']} -> {row['child']}: translation error {row['translation_error_m']:.6g} m, "
              f"rotation error {row['rotation_error_rad']:.6g} rad; match={row['marker_matches_config']}")
    print('Evidence:', output)


if __name__ == '__main__':
    main()
