"""Prepare a per-session simulator-only sensor launch overlay inside the container.

Reads the installed pinned packages; never edits them. Retains all four preprocessing
components, omitting only the hardware/packet decoder already replaced by AWSIM clouds.
"""

import argparse
import ast
import hashlib
import json
from pathlib import Path
import shutil
import xml.etree.ElementTree as ET

from ament_index_python.packages import get_package_share_directory


def blob_sha(data):
    return hashlib.sha1(b'blob ' + str(len(data)).encode() + b'\0' + data).hexdigest()


def replace_once(content, old, new, label):
    if content.count(old) != 1:
        raise RuntimeError(f'Unexpected {label} launch contract')
    return content.replace(old, new, 1)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--session', required=True, type=Path)
    parser.add_argument('--vector-map-heightfit', action='store_true')
    parser.add_argument('--disable-traffic-light-recognition', action='store_true')
    parser.add_argument(
        '--empty-road-perception', action='store_true',
        help='Use Autoware empty-object publisher instead of object recognition; controlled empty-road tests only')
    args = parser.parse_args()
    prefix = args.session / 'sensor-overlay'
    if prefix.exists():
        raise RuntimeError('Refusing to overwrite an existing sensor overlay')
    sources = {
        'common_sensor_launch': Path(get_package_share_directory('common_sensor_launch')),
        'awsim_sensor_kit_launch': Path(get_package_share_directory('awsim_sensor_kit_launch')),
    }
    height_xml = None
    height_relative = Path('launch/pose_initializer.launch.xml')
    if args.vector_map_heightfit:
        sources['autoware_pose_initializer'] = Path(get_package_share_directory('autoware_pose_initializer'))
        height_xml = (sources['autoware_pose_initializer'] / height_relative).read_bytes()
        if blob_sha(height_xml) != 'e2fb71bdaab0641c2b42c1e395bbcb67a04393eb':
            raise RuntimeError('Pose initializer launch differs from inspected source')
        old_height = b'<param name="map_height_fitter.target" value="$(var gnss_initial_pose_auto_fix_target)"/>'
        if height_xml.count(old_height) != 1:
            raise RuntimeError('Unexpected height-fit include contract')
        height_xml = height_xml.replace(old_height, b'<param name="map_height_fitter.target" value="vector_map"/>')
        ET.fromstring(height_xml)
    launch_patches = {}
    if args.disable_traffic_light_recognition or args.empty_road_perception:
        sources['autoware_launch'] = Path(get_package_share_directory('autoware_launch'))
        launch_files = {
            Path('launch/e2e_simulator.launch.xml'): '79af9db87da06b5d01985726eb02bdeba8f6a4d4',
            Path('launch/autoware.launch.xml'): 'f0823bfd20930b72e779a351115b58484bbc5c8c',
        }
        for launch_relative, expected_blob in launch_files.items():
            content = (sources['autoware_launch'] / launch_relative).read_bytes()
            actual_blob = blob_sha(content)
            if actual_blob != expected_blob:
                raise RuntimeError(
                    f'{launch_relative} differs from inspected source: expected {expected_blob}, got {actual_blob}')
            launch_patches[launch_relative] = content
        e2e = launch_patches[Path('launch/e2e_simulator.launch.xml')]
        autoware = launch_patches[Path('launch/autoware.launch.xml')]
        if args.disable_traffic_light_recognition:
            marker = b'  <arg name="traffic_light_namespace" default="[traffic_light]" description="traffic light recognition namespace"/>'
            e2e = replace_once(e2e, marker,
                               marker + b'\n  <arg name="use_traffic_light_recognition" default="true"/>', 'e2e argument')
            marker = b'      <arg name="traffic_light_recognition/use_high_accuracy_detection" value="false"/>'
            e2e = replace_once(e2e, marker,
                               b'      <arg name="use_traffic_light_recognition" value="$(var use_traffic_light_recognition)"/>\n' + marker,
                               'e2e forwarding')
            marker = b'  <arg name="traffic_light_recognition/use_high_accuracy_detection" default="true" description="enable to use high accuracy detection for traffic light recognition"/>'
            autoware = replace_once(autoware, marker,
                                    b'  <arg name="use_traffic_light_recognition" default="true"/>\n' + marker,
                                    'Autoware argument')
            marker = (b'      <arg name="data_path" value="$(var data_path)"/>\n'
                      b'      <arg name="pointcloud_container_name" value="$(var pointcloud_container_name)"/>')
            autoware = replace_once(
                autoware, marker,
                marker + b'\n      <arg name="use_traffic_light_recognition" value="$(var use_traffic_light_recognition)"/>',
                'Autoware traffic-light forwarding')
        if args.empty_road_perception:
            marker = b'  <arg name="perception" default="true" description="launch perception"/>'
            e2e = replace_once(
                e2e, marker,
                marker + b'\n  <arg name="use_empty_dynamic_object_publisher" default="false"/>',
                'e2e empty-road argument')
            marker = b'      <arg name="launch_perception" value="$(var perception)"/>'
            e2e = replace_once(
                e2e, marker,
                marker + b'\n      <arg name="use_empty_dynamic_object_publisher" value="$(var use_empty_dynamic_object_publisher)"/>',
                'e2e empty-road forwarding')
            marker = b'  <arg name="perception_mode" default="lidar" description="select perception mode. camera_lidar_radar_fusion, camera_lidar_fusion, lidar_radar_fusion, lidar, radar"/>'
            autoware = replace_once(
                autoware, marker,
                marker + b'\n  <arg name="use_empty_dynamic_object_publisher" default="false"/>',
                'Autoware empty-road argument')
            marker = (b'      <arg name="data_path" value="$(var data_path)"/>\n'
                      b'      <arg name="pointcloud_container_name" value="$(var pointcloud_container_name)"/>')
            autoware = replace_once(
                autoware, marker,
                marker + b'\n      <arg name="use_empty_dynamic_object_publisher" value="$(var use_empty_dynamic_object_publisher)"/>',
                'Autoware empty-road forwarding')
        for content in (e2e, autoware):
            ET.fromstring(content)
        launch_patches[Path('launch/e2e_simulator.launch.xml')] = e2e
        launch_patches[Path('launch/autoware.launch.xml')] = autoware
    relative = Path('launch/nebula_node_container.launch.py')
    common_bytes = (sources['common_sensor_launch'] / relative).read_bytes()
    lidar_relative = Path('launch/lidar.launch.xml')
    lidar_bytes = (sources['awsim_sensor_kit_launch'] / lidar_relative).read_bytes()
    expected_common = 'b28c89d566a541e2d3eb20a5bf4a7aef2c398798'
    expected_lidar = 'deea80015d4a6610d1331dbe4b15dba0981f4969'
    if blob_sha(common_bytes) != expected_common or blob_sha(lidar_bytes) != expected_lidar:
        raise RuntimeError('Installed sensor launches differ from inspected pin; export and review before patching')
    text = common_bytes.decode('utf-8')
    tree = ast.parse(text)
    setup = next(item for item in tree.body if isinstance(item, ast.FunctionDef) and item.name == 'launch_setup')
    candidates = []
    for statement in setup.body:
        if not isinstance(statement, ast.Expr) or not isinstance(statement.value, ast.Call):
            continue
        call = statement.value
        if not (isinstance(call.func, ast.Attribute) and isinstance(call.func.value, ast.Name)
                and call.func.value.id == 'nodes' and call.func.attr == 'append' and len(call.args) == 1):
            continue
        component = call.args[0]
        if not isinstance(component, ast.Call) or not isinstance(component.func, ast.Name) or component.func.id != 'ComposableNode':
            continue
        package = next((keyword.value for keyword in component.keywords if keyword.arg == 'package'), None)
        if isinstance(package, ast.BinOp) and isinstance(package.left, ast.Constant) and package.left.value == 'nebula_':
            candidates.append(statement)
    if len(candidates) != 1:
        raise RuntimeError('Expected exactly one inspected Nebula decoder component')
    statement = candidates[0]
    lines = text.splitlines(keepends=True)
    lines[statement.lineno - 1:statement.end_lineno] = [
        '    # DriveGuard simulator overlay: AWSIM provides pointcloud_raw_ex.\n',
        '    # Hardware/packet decoder omitted; preprocessing below is unchanged.\n',
    ]
    patched = ''.join(lines)
    compile(patched, str(relative), 'exec')
    remaining = [node for node in ast.walk(ast.parse(patched)) if isinstance(node, ast.Call)
                 and isinstance(node.func, ast.Name) and node.func.id == 'ComposableNode']
    if len(remaining) != 4:
        raise RuntimeError('Preprocessing component count changed unexpectedly')
    old = b'<arg name="launch_driver" default="true"/>'
    if lidar_bytes.count(old) != 1:
        raise RuntimeError('Unexpected AWSIM launch_driver declaration')
    lidar_patched = lidar_bytes.replace(old, b'<arg name="launch_driver" default="false"/>', 1)
    forwarded = b'<arg name="launch_driver" value="$(var launch_driver)"/>'
    if lidar_patched.count(forwarded) != 1:
        raise RuntimeError('Unexpected AWSIM driver include argument')
    lidar_patched = lidar_patched.replace(forwarded, b'<arg name="launch_driver" value="false"/>', 1)
    ET.fromstring(lidar_patched)
    for package, source in sources.items():
        destination = prefix / 'share' / package
        shutil.copytree(source, destination, symlinks=False)
        marker = prefix / 'share/ament_index/resource_index/packages' / package
        marker.parent.mkdir(parents=True, exist_ok=True)
        marker.write_text('', encoding='utf-8')
    (prefix / 'share/common_sensor_launch' / relative).write_text(patched, encoding='utf-8')
    (prefix / 'share/awsim_sensor_kit_launch' / lidar_relative).write_bytes(lidar_patched)
    if height_xml is not None:
        (prefix / 'share/autoware_pose_initializer' / height_relative).write_bytes(height_xml)
        native = sources['autoware_pose_initializer'].parents[1] / 'lib/autoware_pose_initializer'
        if not (native / 'autoware_pose_initializer_node').is_file():
            raise RuntimeError('Underlay initializer executable missing')
        (prefix / 'lib').mkdir(exist_ok=True)
        (prefix / 'lib/autoware_pose_initializer').symlink_to(native, target_is_directory=True)
    for launch_relative, content in launch_patches.items():
        (prefix / 'share/autoware_launch' / launch_relative).write_bytes(content)
    report = {
        'status': 'prepared', 'overlay_prefix': str(prefix), 'original_packages_unchanged': True,
        'source_pin': 'f942598d44b5769353167c76b784323d5c14c8c7',
        'source_pin_scope': 'Launcher sensor launch files',
        'height_fit_source_git_blob': 'e2fb71bdaab0641c2b42c1e395bbcb67a04393eb' if height_xml is not None else None,
        'height_fit_launch_sha256': hashlib.sha256(height_xml).hexdigest() if height_xml is not None else None,
        'original_git_blobs': {'common_launch': expected_common, 'awsim_lidar': expected_lidar},
        'decoder_components_removed': 1, 'preprocessing_components_retained': 4,
        'hardware_monitor_disabled': True,
        'height_fit_target_override': 'vector_map' if height_xml is not None else None,
        'traffic_light_recognition_override': False if args.disable_traffic_light_recognition else None,
        'empty_road_perception': args.empty_road_perception,
        'patched_sha256': {'common_launch': hashlib.sha256(patched.encode()).hexdigest(),
                           'awsim_lidar': hashlib.sha256(lidar_patched).hexdigest()},
        'scope': 'Preparation/syntax only; runtime sensor pipeline and memory qualification still required',
    }
    (args.session / 'sensor-overlay.json').write_text(json.dumps(report, indent=2), encoding='utf-8')
    print('SIMULATOR SENSOR OVERLAY PREPARED: decoder omitted, four preprocessors retained; originals unchanged', flush=True)
    return 0


if __name__ == '__main__':
    raise SystemExit(main())
