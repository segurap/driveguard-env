"""ROS-independent collector for qualified AWSIM truth frames within one run."""

import math


class StopProof:
    """Independent, fresh, advancing post-request truth for a stopped dwell."""
    def __init__(self, requested_at, generation=None, dwell_s=2.0):
        self.requested_at, self.dwell_s = requested_at, dwell_s
        self.monitor = TruthMonitor()
        self.monitor.generation = generation
        self.last_token = None
        self.last_clock = None
        self.clock_advanced_at = requested_at
        self.since_wall = self.since_stamp = None
        self.reasons = ['post-request STOP evidence not received']
        self.speed = None
        self.confirmed = False

    def update(self, topics, now, stop_mode):
        import json
        reasons = []
        for name in ('/clock', '/driveguard/ground_truth'):
            received = topics.get(name, {}).get('last_monotonic')
            if (type(received) not in (int, float) or not math.isfinite(received)
                    or not self.requested_at <= received <= now or now-received > .5):
                reasons.append(name+' lacks fresh post-request evidence')
        mode_received = topics.get('/api/operation_mode/state', {}).get('last_monotonic')
        if (type(mode_received) not in (int, float) or not math.isfinite(mode_received)
                or not 0 <= mode_received <= now):
            reasons.append('operation-mode observation is missing or invalid')
        if not stop_mode:
            reasons.append('STOP operation mode not observed')
        try:
            clock = topics['/clock']['last_sample']['clock']
            sec, nano = clock['sec'], clock['nanosec']
            if type(sec) is not int or sec < 0 or type(nano) is not int or not 0 <= nano < 1000000000:
                raise ValueError('invalid clock')
            stamp = sec+nano/1e9
            self.monitor.clock(stamp)
            if self.last_clock is None or stamp > self.last_clock:
                self.clock_advanced_at = now
            self.last_clock = stamp
            if now-self.clock_advanced_at > .5:
                reasons.append('simulation clock is not advancing')
            truth = topics['/driveguard/ground_truth']
            token = truth['last_monotonic']
            if token != self.last_token and self.requested_at <= token <= now and now-token <= .5:
                self.monitor.observe(json.loads(truth['last_sample']['data']), token)
                self.last_token = token
            if self.monitor.last_received is None or now-self.monitor.last_received > .5:
                reasons.append('independent STOP truth is missing or stale')
            reasons.extend(self.monitor.issues)
            if self.monitor.last_stamp is None or not -.5 <= stamp-self.monitor.last_stamp <= .5:
                reasons.append('truth stamp is not contemporaneous with clock')
            self.speed = self.monitor.observations[-1]['speed_mps'] if self.monitor.observations else None
            if self.speed is None or self.speed > .1:
                reasons.append('independent stopped speed not observed')
        except (KeyError, ValueError, TypeError, OverflowError):
            reasons.append('valid STOP evidence unavailable')
        self.reasons = list(dict.fromkeys(reasons))
        if reasons:
            self.since_wall = self.since_stamp = None
            self.confirmed = False
            return False
        if self.since_wall is None:
            self.since_wall, self.since_stamp = now, self.monitor.last_stamp
        self.confirmed = (now-self.since_wall >= self.dwell_s
                          and self.monitor.last_stamp-self.since_stamp >= self.dwell_s)
        return self.confirmed

    def evidence(self):
        return dict(contract='fresh-post-request-stop-v1', reasons=self.reasons,
                    confirmed=self.confirmed,
                    mode_policy='Retained STOP state; independent clock/truth must remain fresh and advance',
                    samples=len(self.monitor.observations), last_speed_mps=self.speed,
                    last_truth_received_monotonic=self.monitor.last_received,
                    last_truth_stamp_s=self.monitor.last_stamp,
                    dwell_started_monotonic=self.since_wall)


class TruthMonitor:
    def __init__(self, max_gap_s=0.5, stale_after_s=0.5):
        self.max_gap_s = max_gap_s
        self.stale_after_s = stale_after_s
        self.origin_s = None
        self.generation = None
        self.sequence = None
        self.last_stamp = None
        self.last_received = None
        self.last_clock = None
        self.observations = []
        self.clock_trace = []
        self.issues = []
        self.collision = None
        self.route_completed = False

    def issue(self, message):
        if message not in self.issues:
            self.issues.append(message)

    def clock(self, seconds):
        if not math.isfinite(seconds) or (self.last_clock is not None and seconds < self.last_clock):
            self.issue("simulation clock regressed or became invalid")
        self.last_clock = seconds

    def observe(self, frame, received_at):
        try:
            if (type(frame.get("schema_version")) is not int or frame["schema_version"] != 1
                    or frame.get("qualification_case") != "normal"
                    or frame.get("frame_id") != "map" or frame.get("base_link_mapping_qualified") is not True):
                raise ValueError("unqualified truth source or base_link mapping")
            for key in ("epoch", "sequence", "stamp_sec", "stamp_nanosec"):
                if type(frame.get(key)) is not int or frame[key] < 0:
                    raise ValueError("invalid truth counter")
            if (frame["stamp_nanosec"] >= 1000000000 or not isinstance(frame.get("session_id"), str)
                    or not frame["session_id"].strip()):
                raise ValueError("invalid truth timestamp/session")
            stamp = frame["stamp_sec"] + frame["stamp_nanosec"] / 1e9
            generation = (frame["session_id"], frame["epoch"])
            if self.generation is not None and generation != self.generation:
                raise ValueError("truth session or epoch changed during run")
            if self.sequence is not None and (frame["sequence"] <= self.sequence or stamp <= self.last_stamp):
                raise ValueError("truth samples reordered or clock reset")
            if self.last_stamp is not None and stamp - self.last_stamp > self.max_gap_s:
                raise ValueError("truth sample gap exceeds bound")
            p, v, q, arm, omega = (frame[key] for key in ("position_m", "linear_velocity_body_mps", "orientation",
                                                        "base_link_offset_body_m", "angular_velocity_body_radps"))
            values = [p[a] for a in "xyz"] + [v[a] for a in "xyz"] + [q[a] for a in "xyzw"]
            values += [arm[a] for a in "xyz"] + [omega[a] for a in "xyz"]
            if any(type(value) not in (int, float) or not math.isfinite(value) for value in values):
                raise ValueError("nonfinite truth geometry")
            if abs(math.sqrt(sum(q[a] ** 2 for a in "xyzw")) - 1) > 0.001:
                raise ValueError("nonunit truth orientation")
            if (frame.get("collision_truth_qualified") is not True
                    or frame.get("collision_policy_id") != "ego-nonwheel-body-v1"
                    or frame.get("initial_contact_state_known") is not True
                    or frame.get("contact_query_complete") is not True
                    or type(frame.get("collision_seen_in_epoch")) is not bool
                    or type(frame.get("active_contact_count")) is not int
                    or frame["active_contact_count"] < 0
                    or len(frame.get("contacts", [])) != frame["active_contact_count"]):
                raise ValueError("collision coverage is unknown")
            x, y, z, w = (q[a] for a in "xyzw")
            a, b, c = (arm[key] for key in "xyz")
            tx, ty, tz = 2*(y*c-z*b), 2*(z*a-x*c), 2*(x*b-y*a)
            offset_x, offset_y = a+w*tx+y*tz-z*ty, b+w*ty+z*tx-x*tz
            cross = (omega["y"]*c-omega["z"]*b, omega["z"]*a-omega["x"]*c,
                     omega["x"]*b-omega["y"]*a)
            speed = math.sqrt(sum((v[axis] + cross[i])**2 for i, axis in enumerate("xyz")))
            if self.origin_s is None:
                self.origin_s = stamp
            self.observations.append(dict(timestamp_s=stamp-self.origin_s, x_m=p["x"]+offset_x,
                                          y_m=p["y"]+offset_y, speed_mps=speed))
            self.clock_trace.append(dict(session_id=generation[0], epoch=generation[1], stamp_s=stamp))
            self.generation, self.sequence, self.last_stamp = generation, frame["sequence"], stamp
            self.last_received = received_at
            self.collision = bool(self.collision or frame["active_contact_count"] or frame["collision_seen_in_epoch"])
        except (ValueError, KeyError, TypeError, OverflowError) as error:
            self.issue(str(error))

    def check_stale(self, now):
        if self.last_received is None or now - self.last_received > self.stale_after_s:
            self.issue("independent truth is missing or stale")

    def evidence(self, aborted=False, stop_request_time_s=None, stop_request_delivered=None):
        return dict(observations=self.observations, route_completed=self.route_completed,
                    collision_detected=self.collision, operator_aborted=aborted,
                    stop_request_time_s=stop_request_time_s, stop_request_delivered=stop_request_delivered,
                    issues=self.issues)
