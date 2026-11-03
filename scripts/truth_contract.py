"""ROS-free protocol checks; protocol validity does not certify simulator truth."""
import math


def validate_frame(frame):
    if (type(frame.get('schema_version')) is not int or frame['schema_version'] != 1
            or frame.get('frame_id') != 'map' or not isinstance(frame.get('session_id'), str)
            or not frame['session_id'].strip()):
        raise ValueError('Unexpected truth schema/frame/session')
    for key in ('epoch', 'sequence', 'stamp_sec', 'stamp_nanosec'):
        if type(frame.get(key)) is not int or frame[key] < 0:
            raise ValueError('Invalid counter/time: ' + key)
    if frame['stamp_nanosec'] >= 1000000000:
        raise ValueError('Nanoseconds out of range')
    for key, axes in (('position_m', 'xyz'), ('linear_velocity_body_mps', 'xyz'),
                      ('angular_velocity_body_radps', 'xyz'), ('orientation', 'xyzw')):
        values = frame.get(key, {})
        if any(type(values.get(axis)) not in (float, int) or not math.isfinite(values[axis]) for axis in axes):
            raise ValueError('Missing/nonfinite state: ' + key)
    if abs(math.sqrt(sum(frame['orientation'][axis] ** 2 for axis in 'xyzw')) - 1) > 1e-3:
        raise ValueError('Nonunit orientation')
    if type(frame.get('active_contact_count')) is not int or frame['active_contact_count'] < 0:
        raise ValueError('Invalid contact count')
    if len(frame.get('contacts', [])) != frame['active_contact_count']:
        raise ValueError('Contact count/list mismatch')


def collision_state(frame):
    """Unknown until contact coverage and collision classification are qualified."""
    if frame.get('initial_contact_state_known') is not True or frame.get('collision_truth_qualified') is not True:
        return None
    return bool(frame['active_contact_count']) or frame.get('collision_seen_in_epoch') is True


class ReorderedFrameError(ValueError):
    """A valid frame arrived behind an already accepted frame in one generation."""


class StreamOrder:
    def __init__(self):
        self.generation = None
        self.sequence = None
        self.stamp = None
        self.retired_sessions = set()

    def accept(self, frame):
        validate_frame(frame)
        generation = (frame['session_id'], frame['epoch'])
        stamp = frame['stamp_sec'] * 1000000000 + frame['stamp_nanosec']
        changed = self.generation is not None and generation != self.generation
        if generation[0] in self.retired_sessions:
            raise ValueError('Stale retired session')
        if self.generation is not None and generation[0] == self.generation[0] and generation[1] < self.generation[1]:
            raise ValueError('Stale epoch regression')
        if generation == self.generation and (frame['sequence'] <= self.sequence or stamp < self.stamp):
            raise ReorderedFrameError('Reordered sequence/backward time inside one generation')
        if self.generation is not None and generation[0] != self.generation[0]:
            self.retired_sessions.add(self.generation[0])
        self.generation, self.sequence, self.stamp = generation, frame['sequence'], stamp
        return changed
