"""Full-profile readiness from live sensor and perception outputs, never fake objects."""

import math
import struct


IMAGE = '/sensing/camera/traffic_light/image_raw'
INFO = '/sensing/camera/traffic_light/camera_info'
OBJECTS = '/perception/object_recognition/objects'
SIGNALS = '/perception/traffic_light_recognition/traffic_signals'
LIDAR = '/sensing/lidar/top/pointcloud_raw'
REQUIRED = {IMAGE, INFO, OBJECTS, SIGNALS, LIDAR, '/sensing/imu/tamagawa/imu_raw',
            '/sensing/imu/imu_data', '/sensing/gnss/pose', '/sensing/gnss/pose_with_covariance'}
CONTRACT_ID = 'full-v2-native-gnss-1hz'
# The pinned Unity scene's GNSS component has _outputHz: 1. High-rate/scoring
# streams retain 0.5 s; GNSS gets one native period plus that transport allowance.
MAX_AGE_S = {name: 1.5 if name.startswith('/sensing/gnss/') else 0.5 for name in REQUIRED}


def image_metadata(payload):
    """Read Image metadata from CDR1 without materializing its multi-megabyte pixels."""
    data = memoryview(payload)
    if len(data) < 4 or bytes(data[:4]) not in (b'\x00\x01\x00\x00', b'\x00\x00\x00\x00'):
        raise ValueError('unsupported image CDR encapsulation')
    endian = '<' if data[1] else '>'
    offset = 4

    def scalar(code):
        nonlocal offset
        size = struct.calcsize(code)
        offset += (-(offset - 4)) % size
        if offset + size > len(data):
            raise ValueError('truncated image CDR scalar')
        value = struct.unpack_from(endian + code, data, offset)[0]
        offset += size
        return value

    def string():
        nonlocal offset
        size = scalar('I')
        if not size or offset + size > len(data) or data[offset + size - 1] != 0:
            raise ValueError('invalid image CDR string')
        value = bytes(data[offset:offset + size - 1]).decode('utf-8')
        offset += size
        return value

    sec, nanosec = scalar('i'), scalar('I')
    frame = string()
    height, width = scalar('I'), scalar('I')
    encoding = string()
    bigendian, step, size = scalar('B'), scalar('I'), scalar('I')
    if bigendian not in (0, 1) or size != len(data) - offset:
        raise ValueError('invalid image CDR payload length or byte order')
    return dict(header=dict(stamp=dict(sec=sec, nanosec=nanosec), frame_id=frame),
                height=height, width=width, encoding=encoding, step=step, data_bytes=size)


def stamp_seconds(sample):
    stamp = sample.get('header', {}).get('stamp', sample.get('stamp', {}))
    if type(stamp.get('sec')) is not int or type(stamp.get('nanosec')) is not int:
        raise ValueError('missing perception timestamp')
    if stamp['sec'] < 0 or not 0 <= stamp['nanosec'] < 1000000000:
        raise ValueError('invalid perception timestamp')
    return stamp['sec'] + stamp['nanosec'] / 1e9


def perception_reasons(topics, now, max_age_s=0.5):
    reasons = []
    clock = topics.get('/clock', {}).get('last_sample', {}).get('clock', {})
    try:
        clock_s = stamp_seconds({'stamp': clock})
    except ValueError:
        return ['full perception requires a valid simulation clock']
    for topic in sorted(REQUIRED):
        entry = topics.get(topic, {})
        sample = entry.get('last_sample', {})
        allowed_age = MAX_AGE_S.get(topic, max_age_s)
        if now - entry.get('last_monotonic', -math.inf) > allowed_age:
            reasons.append(topic + ' has no fresh callback')
        try:
            age = clock_s - stamp_seconds(sample)
            if age > allowed_age or age < -max_age_s:
                reasons.append(topic + f' stamp is stale or ahead of simulation clock (age={age:.3f}s, '
                               f'allowed=-{max_age_s:.3f}..{allowed_age:.3f}s)')
        except ValueError:
            reasons.append(topic + ' has no valid stamp')
    image = topics.get(IMAGE, {}).get('last_sample', {})
    info = topics.get(INFO, {}).get('last_sample', {})
    if (not image.get('width', 0) or not image.get('height', 0) or not image.get('step', 0)
            or image.get('data_bytes') != image.get('step', 0) * image.get('height', 0)):
        reasons.append('camera image payload layout is invalid')
    if (not image.get('header', {}).get('frame_id')
            or image.get('header', {}).get('frame_id') != info.get('header', {}).get('frame_id')):
        reasons.append('camera image/info frame mismatch')
    return reasons
