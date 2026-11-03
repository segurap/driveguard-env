"""Audit the unpacked Unity build scene's ego-root to base_link marker chain.

Deliberately supports only identity intermediate rotations and unit scales;
fails instead of silently miscomposing another scene layout. Source evidence
does not certify the marker's alignment with Autoware's live robot description.
"""
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re


def reference(block, field):
    match = re.search(r'^  ' + re.escape(field) + r': \{fileID: (\d+)\}', block, re.M)
    if not match:
        raise ValueError('Missing local reference: ' + field)
    return match[1]


def vector(block, field):
    match = re.search(r'^  ' + re.escape(field) + r': \{([^}]+)\}', block, re.M)
    if not match:
        raise ValueError('Missing transform value: ' + field)
    return {axis: float(value) for axis, value in re.findall(r'([xyzw]): ([^,}]+)', match[1])}


def audit(scene, ego_guid):
    blocks = {match[2]: (match[1], match[3]) for match in re.finditer(
        r'^--- !u!(\d+) &(\d+)\n(.*?)(?=^--- |\Z)', scene, re.M | re.S)}
    egos = [text for kind, text in blocks.values() if kind == '114' and 'guid: ' + ego_guid + ',' in text]
    if len(egos) != 1:
        raise ValueError('Expected exactly one unpacked EgoVehicle component')
    ego = egos[0]
    root = reference(ego, '_vehicleTransform')
    vehicle_object = reference(blocks[reference(ego, '_vehicle')][1], 'm_GameObject')
    body_object = reference(blocks[reference(ego, '_vehicleRigidbody')][1], 'm_GameObject')
    if vehicle_object != body_object or reference(blocks[root][1], 'm_GameObject') != vehicle_object:
        raise ValueError('Vehicle, rigidbody and pose reference do not share an object')
    transforms = {key: text for key, (kind, text) in blocks.items() if kind == '4'}

    def name(transform):
        obj = blocks[reference(transforms[transform], 'm_GameObject')][1]
        return re.search(r'^  m_Name: (.+)$', obj, re.M)[1]

    candidates = []
    for key in transforms:
        if name(key) != 'base_link':
            continue
        chain, current, seen = [], key, set()
        while current != root and current != '0':
            if current in seen:
                raise ValueError('Transform hierarchy cycle')
            seen.add(current)
            chain.append(current)
            current = reference(transforms[current], 'm_Father')
        if current == root:
            candidates.append(chain)
    if len(candidates) != 1:
        raise ValueError('Expected exactly one base_link descendant of ego root')
    offset = dict(x=0.0, y=0.0, z=0.0)
    chain = []
    for key in reversed(candidates[0]):
        text = transforms[key]
        rotation, scale = vector(text, 'm_LocalRotation'), vector(text, 'm_LocalScale')
        if any(abs(rotation[a]) > 1e-8 for a in 'xyz') or abs(abs(rotation['w']) - 1) > 1e-8:
            raise ValueError('Nonidentity intermediate rotation requires full composition')
        if any(abs(scale[a] - 1) > 1e-8 for a in 'xyz'):
            raise ValueError('Nonunit scale requires full composition')
        position = vector(text, 'm_LocalPosition')
        for axis in 'xyz':
            offset[axis] += position[axis]
        chain.append({'name': name(key), 'file_id': key, 'local_position_unity_m': position})
    return {'ego_root_name': name(root), 'chain': chain, 'offset_unity_body_m': offset,
            'offset_ros_body_m': dict(x=offset['z'], y=-offset['x'], z=offset['y']),
            'relative_orientation_ros_xyzw': [0, 0, 0, 1],
            'pose_rule': 'p_map_base = p_map_body + R_map_body * offset_ros_body_m',
            'velocity_rule': 'v_base_body = v_root_body + omega_body cross offset_ros_body_m',
            'base_link_mapping_qualified': False, 'scoring_ready': False,
            'remaining': 'Compare marker/extrinsics to live Autoware TF and verify in-player transform during motion.'}


def main():
    root = Path(__file__).resolve().parents[1]
    assets = root / 'artifacts/AWSIM/Assets/Awsim'
    scene = assets / 'Scenes/AutowareSimulationURPDemo.unity'
    meta = assets / 'Scenes/AutowareSimulationDemo/EgoVehicle.cs.meta'
    guid = re.search(r'^guid: (\w+)', meta.read_text(), re.M)[1]
    result = audit(scene.read_text(encoding='utf-8'), guid)
    output = root / 'artifacts/phase1' / ('truth-frame-audit-' + datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    output.mkdir(parents=True)
    result['inputs'] = []
    for source in (scene, meta, Path(__file__).resolve(), assets / 'Scripts/Common/Ros2/Ros2Utility.cs'):
        data = source.read_bytes()
        (output / source.name).write_bytes(data)
        result['inputs'].append({'path': str(source), 'snapshot': source.name, 'sha256': hashlib.sha256(data).hexdigest()})
    (output / 'review.json').write_text(json.dumps(result, indent=2), encoding='utf-8')
    print('SOURCE FRAME AUDIT: ego root and rigidbody match; unique base_link chain verified')
    print('ROS body offset (m):', result['offset_ros_body_m'])
    print('Runtime/Autoware TF calibration still pending. Evidence:', output)


if __name__ == '__main__':
    main()
