"""Passive active-window evidence capture; never issues vehicle commands."""

import json
import math

from .monitor import TruthMonitor


class BaselineCapture:
    def __init__(self, armed_at, topics, timeout_s=60.0):
        self.armed_at = armed_at
        self.timeout_s = timeout_s
        self.monitor = TruthMonitor()
        self.tokens = {name: topics.get(name, {}).get("last_monotonic")
                       for name in ("/clock", "/driveguard/ground_truth")}
        self.clock_received = None
        self.clock_advanced_at = armed_at
        self.aborted = False
        self.stop_request_time_s = None
        self.stop_request_delivered = None
        try:
            frame = json.loads(topics["/driveguard/ground_truth"]["last_sample"]["data"])
            self.monitor.generation = (frame["session_id"], frame["epoch"])
        except (KeyError, TypeError, ValueError) as error:
            self.monitor.issue("capture readiness identity unavailable: " + str(error))

    def update(self, topics, now):
        for name in ("/clock", "/driveguard/ground_truth"):
            entry = topics.get(name, {})
            token = entry.get("last_monotonic")
            if token == self.tokens[name]:
                continue
            self.tokens[name] = token
            if (type(token) not in (int, float) or not math.isfinite(token)
                    or not self.armed_at <= token <= now or now - token > 0.5):
                self.monitor.issue(name + " callback is missing, stale or outside the active window")
                continue
            try:
                if name == "/clock":
                    clock = entry["last_sample"]["clock"]
                    sec, nano = clock["sec"], clock["nanosec"]
                    if type(sec) is not int or sec < 0 or type(nano) is not int or not 0 <= nano < 10**9:
                        raise ValueError("invalid simulation clock")
                    stamp = sec + nano / 10**9
                    if self.monitor.last_clock is None or stamp > self.monitor.last_clock:
                        self.clock_advanced_at = token
                    self.monitor.clock(stamp)
                    self.clock_received = token
                    if self.monitor.origin_s is None:
                        self.monitor.origin_s = stamp
                else:
                    frame = json.loads(entry["last_sample"]["data"])
                    stamp = frame["stamp_sec"] + frame["stamp_nanosec"] / 10**9
                    if self.monitor.origin_s is None:
                        continue
                    if not self.monitor.observations and stamp < self.monitor.origin_s:
                        continue
                    if self.clock_received is None or now - self.clock_received > 0.5:
                        raise ValueError("truth lacks contemporaneous simulation clock")
                    if not 0 <= stamp - self.monitor.origin_s <= self.timeout_s:
                        raise ValueError("truth timestamp is outside the run window")
                    if abs(stamp - self.monitor.last_clock) > 0.5:
                        raise ValueError("truth and simulation clock disagree")
                    self.monitor.observe(frame, token)
            except (KeyError, TypeError, ValueError, OverflowError) as error:
                self.monitor.issue("active-window evidence unavailable: " + str(error))
        if now - self.armed_at > 0.5:
            self.monitor.check_stale(now)
        if now - self.armed_at > 0.5 and (self.clock_received is None or now - self.clock_received > 0.5):
            self.monitor.issue("active-window simulation clock is missing or stale")
        if now - self.clock_advanced_at > 0.5:
            self.monitor.issue("active-window simulation clock is not advancing")

    def goal_completed(self):
        self.monitor.route_completed = True

    def request_stop(self):
        self.aborted = True
        if self.monitor.origin_s is not None and self.monitor.last_clock is not None:
            elapsed = self.monitor.last_clock - self.monitor.origin_s
            if 0 <= elapsed <= self.timeout_s:
                self.stop_request_time_s = elapsed
        if self.stop_request_time_s is None:
            self.monitor.issue("safety stop request has no qualified run-relative clock")

    def stop_delivered(self, delivered):
        if self.stop_request_time_s is not None:
            self.stop_request_delivered = delivered

    def evidence(self):
        return self.monitor.evidence(self.aborted, self.stop_request_time_s, self.stop_request_delivered)


def save_capture(capture, output, report):
    evidence = capture.evidence() if capture else TruthMonitor().evidence()
    if capture is None:
        evidence["issues"].append("autonomous active-window capture never started")
    report["clock_origin_s"] = capture.monitor.origin_s if capture else None
    report["baseline_capture_issues"] = list(evidence["issues"])
    output.write_text(json.dumps(evidence, indent=2, allow_nan=False) + "\n", encoding="utf-8")
