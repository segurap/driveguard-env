"""Version-1 map goal geometry and continuous stopped-dwell from independent truth.

No autonomy-stack route-state input. Unqualified base_link mapping returns unknown
unless explicitly exercising qualification fixtures. Goal location must be frozen
from the selected map/route before use; sample scenario coordinates are not a route.
"""
from dataclasses import dataclass
import math

from truth_contract import ReorderedFrameError, StreamOrder


def rotate(q, vector):
    x, y, z, w = (q[a] for a in 'xyzw')
    a, b, c = vector
    # Unit-quaternion vector rotation, including roll/pitch for marker offsets.
    tx, ty, tz = 2 * (y*c-z*b), 2 * (z*a-x*c), 2 * (x*b-y*a)
    return [a+w*tx+y*tz-z*ty, b+w*ty+z*tx-x*tz, c+w*tz+x*ty-y*tx]


@dataclass(frozen=True)
class GoalContract:
    x: float
    y: float
    z: float
    yaw: float
    radius_m: float = 0.5
    height_tolerance_m: float = 0.25
    yaw_tolerance_rad: float = 0.2
    stop_speed_mps: float = 0.1
    dwell_seconds: float = 2.0
    max_gap_seconds: float = 0.5

    def __post_init__(self):
        for key, value in vars(self).items():
            if type(value) not in (int, float) or not math.isfinite(value):
                raise ValueError('Invalid goal field: ' + key)
        if any(getattr(self, k) <= 0 for k in ('radius_m', 'height_tolerance_m', 'yaw_tolerance_rad',
                                              'dwell_seconds', 'max_gap_seconds')) or self.stop_speed_mps < 0:
            raise ValueError('Invalid goal thresholds')


class GoalTracker:
    def __init__(self, contract, qualification_only=False):
        self.contract = contract
        self.qualification_only = qualification_only
        self.order = StreamOrder()
        self.entered = None
        self.last_time = None
        self.dropped_reordered = 0
        self.consecutive_reordered = 0

    def observe(self, frame):
        try:
            changed = self.order.accept(frame)
        except ReorderedFrameError:
            self.entered = None
            self.dropped_reordered += 1
            self.consecutive_reordered += 1
            if self.consecutive_reordered > 3:
                raise ValueError('Repeated reordered truth samples')
            return False
        self.consecutive_reordered = 0
        now = frame['stamp_sec'] + frame['stamp_nanosec'] / 1e9
        if changed or (self.last_time is not None and now-self.last_time > self.contract.max_gap_seconds):
            self.entered = None
        self.last_time = now
        if frame.get('base_link_mapping_qualified') is not True and not self.qualification_only:
            self.entered = None
            return None
        offset = frame.get('base_link_offset_body_m')
        if not isinstance(offset, dict) or any(type(offset.get(a)) not in (int, float) or not math.isfinite(offset[a]) for a in 'xyz'):
            raise ValueError('Missing/invalid base_link offset')
        delta = rotate(frame['orientation'], [offset[a] for a in 'xyz'])
        p = [frame['position_m'][a]+delta[i] for i, a in enumerate('xyz')]
        q = frame['orientation']
        yaw = math.atan2(2*(q['w']*q['z']+q['x']*q['y']), 1-2*(q['y']**2+q['z']**2))
        error = math.atan2(math.sin(yaw-self.contract.yaw), math.cos(yaw-self.contract.yaw))
        c = self.contract
        omega = [frame['angular_velocity_body_radps'][a] for a in 'xyz']
        arm = [offset[a] for a in 'xyz']
        cross = [omega[1]*arm[2]-omega[2]*arm[1], omega[2]*arm[0]-omega[0]*arm[2],
                 omega[0]*arm[1]-omega[1]*arm[0]]
        speed = math.sqrt(sum((frame['linear_velocity_body_mps'][a]+cross[i])**2 for i, a in enumerate('xyz')))
        inside = (math.hypot(p[0]-c.x, p[1]-c.y) <= c.radius_m and abs(p[2]-c.z) <= c.height_tolerance_m
                  and abs(error) <= c.yaw_tolerance_rad and speed <= c.stop_speed_mps)
        if not inside:
            self.entered = None
            return False
        if self.entered is None:
            self.entered = now
        return now-self.entered >= c.dwell_seconds
