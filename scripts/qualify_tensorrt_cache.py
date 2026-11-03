"""Isolated ROS image inference comparison and rebuild fallback qualification."""
import argparse
import hashlib
import json
import math
import os
from pathlib import Path
import random
import shutil
import signal
import subprocess
import time

import rclpy
from rclpy.qos import qos_profile_sensor_data
from rosidl_runtime_py.convert import message_to_ordereddict
from sensor_msgs.msg import Image
from tier4_perception_msgs.msg import TrafficLightArray, TrafficLightRoi, TrafficLightRoiArray


def stop(process):
    for sig, seconds in ((signal.SIGINT, 10), (signal.SIGTERM, 5), (signal.SIGKILL, 5)):
        if process.poll() is not None:
            return
        os.killpg(process.pid, sig)
        try:
            process.wait(timeout=seconds)
        except subprocess.TimeoutExpired:
            continue
    if process.poll() is None:
        raise RuntimeError('Owned classifier did not exit')


def close_values(a, b):
    if isinstance(a, dict):
        return a.keys() == b.keys() and all(close_values(a[k], b[k]) for k in a)
    if isinstance(a, list):
        return len(a) == len(b) and all(close_values(x, y) for x, y in zip(a, b))
    if isinstance(a, float):
        return math.isfinite(a) and math.isclose(a, b, abs_tol=1e-5, rel_tol=1e-5)
    return a == b


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--directory', type=Path, required=True)
    args = parser.parse_args()
    directory = args.directory
    directory.mkdir()
    models = Path('/home/dev/autoware_data/ml_models')
    report = {'status': 'running', 'cases': [], 'scope': 'Synthetic image smoke test; not detection accuracy'}
    before = {str(p): hashlib.sha256(p.read_bytes()).hexdigest()
              for p in (models / 'traffic_light_classifier').iterdir() if p.suffix in ('.onnx', '.engine')}
    rclpy.init()
    node = rclpy.create_node('driveguard_classifier_qualification')
    received = []
    subscription = node.create_subscription(TrafficLightArray, '/classified/traffic_signals', received.append, 10)
    image_pub = node.create_publisher(Image, '/traffic_light_classifier/image_raw', qos_profile_sensor_data)
    roi_pub = node.create_publisher(TrafficLightRoiArray, '/traffic_light_classifier/rois', 10)
    rng = random.Random(553)
    pixels = [bytes(rng.randrange(40, 211) for _ in range(64 * 64 * 3)) for _ in range(3)]
    try:
        for kind, light_type in (('car', 0), ('pedestrian', 1)):
            outputs = {}
            for mode in (0, 1):
                print(f'INFERENCE START: {kind} mode={mode}', flush=True)
                env = dict(os.environ, DRIVEGUARD_TRT_CACHE_FIRST=str(mode))
                with (directory / f'{kind}-{mode}.log').open('w') as log:
                    process = subprocess.Popen([
                        'ros2', 'launch', 'autoware_traffic_light_classifier',
                        f'{kind}_traffic_light_classifier.launch.xml', f'data_path:={models}', 'build_only:=false'],
                        env=env, stdin=subprocess.DEVNULL, stdout=log, stderr=subprocess.STDOUT,
                        start_new_session=True)
                    try:
                        ready = time.monotonic() + 100
                        while not (image_pub.get_subscription_count() and roi_pub.get_subscription_count()):
                            rclpy.spin_once(node, timeout_sec=0.05)
                            if process.poll() is not None or time.monotonic() > ready:
                                raise RuntimeError('Classifier input subscriptions not ready')
                        values = []
                        for image_data in pixels:
                            received.clear()
                            image = Image(height=64, width=64, encoding='rgb8', step=64 * 3, data=image_data)
                            image.header.stamp = node.get_clock().now().to_msg()
                            image.header.frame_id = 'qualification_camera'
                            roi = TrafficLightRoi(traffic_light_id=553, traffic_light_type=light_type)
                            roi.roi.width = roi.roi.height = 64
                            rois = TrafficLightRoiArray(header=image.header, rois=[roi])
                            deadline = time.monotonic() + 30
                            while not any(msg.header.stamp == image.header.stamp for msg in received) and time.monotonic() < deadline:
                                image_pub.publish(image)
                                roi_pub.publish(rois)
                                rclpy.spin_once(node, timeout_sec=0.1)
                            matches = [msg for msg in received if msg.header.stamp == image.header.stamp]
                            if not matches or not matches[-1].signals or not matches[-1].signals[0].elements:
                                report['last_received'] = [message_to_ordereddict(msg) for msg in received[-3:]]
                                raise RuntimeError('No classified nonempty response for exact synthetic ROI timestamp')
                            values.append(message_to_ordereddict(matches[-1])['signals'])
                        outputs[mode] = values
                    finally:
                        stop(process)
                report['cases'].append({'kind': kind, 'mode': mode, 'outputs': values, 'status': 'passed'})
            if not close_values(outputs[0], outputs[1]):
                raise RuntimeError(f'Inference mismatch: {kind}')
            print(f'INFERENCE PASS: {kind}, three images matched within 1e-5', flush=True)
        for scenario in ('missing', 'truncated'):
            print(f'FALLBACK START: {scenario}', flush=True)
            target = directory / scenario
            shutil.copytree(models / 'traffic_light_classifier', target / 'traffic_light_classifier',
                            ignore=shutil.ignore_patterns('*.engine', '*.json', '.git'))
            engine = target / 'traffic_light_classifier/traffic_light_classifier_mobilenetv2_batch_6.engine'
            if scenario == 'truncated':
                engine.write_bytes(b'xx')
            with (directory / f'fallback-{scenario}.log').open('w') as log:
                process = subprocess.Popen(['ros2', 'launch', 'autoware_traffic_light_classifier',
                    'car_traffic_light_classifier.launch.xml', f'data_path:={target}', 'build_only:=true'],
                    env=dict(os.environ, DRIVEGUARD_TRT_CACHE_FIRST='1'), stdin=subprocess.DEVNULL,
                    stdout=log, stderr=subprocess.STDOUT, start_new_session=True)
                try:
                    code = process.wait(timeout=240)
                finally:
                    stop(process)
            text = (directory / f'fallback-{scenario}.log').read_text()
            if code or not engine.is_file() or engine.stat().st_size < 1024 or 'Engine build completed' not in text:
                raise RuntimeError(f'Rebuild failed: {scenario}')
            report['cases'].append({'scenario': scenario, 'status': 'passed', 'engine_size': engine.stat().st_size})
            print(f'FALLBACK PASS: {scenario}', flush=True)
        report['original_inputs_unchanged'] = all(hashlib.sha256(Path(p).read_bytes()).hexdigest() == h
                                                 for p, h in before.items())
        if not report['original_inputs_unchanged']:
            raise RuntimeError('Original model/cache input changed')
        report['input_sha256'] = before
        report['status'] = 'passed'
    except Exception as error:
        report.update(status='failed', error=str(error))
        raise
    finally:
        node.destroy_subscription(subscription)
        node.destroy_node()
        rclpy.shutdown()
        (directory / 'qualification.json').write_text(json.dumps(report, indent=2))


if __name__ == '__main__':
    main()
