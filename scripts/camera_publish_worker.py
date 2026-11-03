"""Opt-in diagnostic: isolate serialized image publication in an owned process.

One in-flight image plus one pending item; drop new arrivals when full. ROS imports
stay inside the child so queue/lifecycle tests can run without ROS on Windows.
"""

import json
import faulthandler
import atexit
import multiprocessing
import os
from pathlib import Path
from queue import Empty, Full
import time
from process_exit_observer import ProcessExitObserver, parse_stat


def write_state(path, state):
    state['updated_monotonic'] = time.monotonic()
    temporary = Path(path).with_suffix('.tmp')
    temporary.write_text(json.dumps(state, indent=2), encoding='utf-8')
    temporary.replace(path)


def enqueue_nowait(queue, item):
    try:
        queue.put_nowait(item)
        return True
    except Full:
        return False


def camera_payload(message, raw, serializer):
    """Keep received CDR bytes unchanged; typed comparison mode serializes once."""
    if raw:
        if not isinstance(message, bytes):
            raise TypeError('Raw camera subscription must deliver serialized bytes')
        return message
    return serializer(message)


def arm_parent_death(owner_pid):
    import ctypes
    import signal
    import sys
    if sys.platform != 'linux':
        raise RuntimeError('The ROS image worker requires the Linux container')
    library = ctypes.CDLL(None, use_errno=True)
    library.prctl.argtypes = [ctypes.c_int, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong, ctypes.c_ulong]
    library.prctl.restype = ctypes.c_int
    if library.prctl(1, signal.SIGKILL, 0, 0, 0) != 0:  # PR_SET_PDEATHSIG
        raise OSError(ctypes.get_errno(), 'Could not arm owned-worker parent-death signal')
    if os.getppid() != owner_pid:  # Close the parent-death-before-prctl race.
        os._exit(70)


def teardown_ros(node, context, phase):
    phase('node_destroy')
    if node is not None:
        node.destroy_node()
    phase('context_shutdown')
    if context is not None:
        context.try_shutdown()
    phase('ros_teardown_complete')


class ExitTrace:
    """Retain stack capture after the worker target returns, through spawn finalizers."""
    def __init__(self, path, state):
        self.path, self.state = path, state
        self.log = Path(path).with_suffix('.teardown.log').open('w', encoding='utf-8')
        self.finished = False
        self.phase('teardown_entered')
        faulthandler.dump_traceback_later(0.25, repeat=True, file=self.log)
        # The bound callback retains the open log until Python's atexit phase.
        atexit.register(self.finish)

    def phase(self, name):
        self.state['teardown_phase'] = name
        self.state.setdefault('teardown_history', []).append({'phase': name, 'monotonic': time.monotonic()})
        write_state(self.path, self.state)

    def finish(self, invocation='atexit'):
        if self.finished:
            return
        try:
            self.phase('atexit_entered' if invocation == 'atexit' else 'worker_finalize_entered')
            self.phase('watchdog_cancel')
            faulthandler.cancel_dump_traceback_later()
            self.phase('watchdog_cancelled')
            self.phase('trace_log_close')
            self.log.close()
            if self.state['status'] != 'failed':
                self.state['status'] = 'stopped'
            self.phase('trace_log_closed')
        finally:
            self.finished = True


def exit_clean_worker(tracer, exit_process=os._exit):
    """Owned child only, after successful explicit ROS teardown.

The child consumes IPC but never starts a queue feeder. OS exit releases its read
handles; the parent retains delivery accounting and closes its queue separately.
Do not invoke this on a publish/teardown failure or from the parent process.
"""
    if tracer.state.get('status') == 'failed' or tracer.state.get('teardown_phase') != 'worker_return':
        raise RuntimeError('Clean exit requires successful completed worker teardown')
    tracer.finish(invocation='worker')
    tracer.phase('clean_process_exit_requested')
    exit_process(0)


def publisher_loop(routes, domain, uri, queue, stopping, path, owner_pid):
    arm_parent_death(owner_pid)
    os.environ['CYCLONEDDS_URI'] = uri
    os.environ['ROS_DOMAIN_ID'] = str(domain)
    from rclpy.context import Context
    from rclpy.node import Node
    from rclpy.qos import DurabilityPolicy, QoSProfile, ReliabilityPolicy
    from rosidl_runtime_py.utilities import get_message

    state = {'status': 'starting', 'process_id': os.getpid(), 'owner_pid': owner_pid,
             'start_ticks': parse_stat(Path(f'/proc/{os.getpid()}/stat').read_text())['start_ticks'],
             'parent_death_signal': 'SIGKILL', 'forwarded': {}, 'in_flight': None}
    context, node = None, None
    try:
        context = Context()
        context.init(args=[], domain_id=domain)
        node = Node('driveguard_camera_publish_worker', context=context,
                    enable_rosout=False, start_parameter_services=False)
        publishers = {}
        for route in routes:
            qos = QoSProfile(depth=route['depth'], durability=DurabilityPolicy.VOLATILE,
                             reliability=ReliabilityPolicy.RELIABLE if route['reliable'] else ReliabilityPolicy.BEST_EFFORT)
            publishers[route['topic']] = node.create_publisher(get_message(route['type']), route['topic'], qos)
        state['status'] = 'ready'
        write_state(path, state)
        while not stopping.is_set():
            try:
                topic, payload, enqueued = queue.get(timeout=0.1)
            except Empty:
                continue
            started = time.monotonic()
            state['in_flight'] = {'topic': topic, 'started_monotonic': started,
                                  'queue_wait_seconds': started - enqueued}
            state['matched_readers'] = {name: publisher.get_subscription_count() for name, publisher in publishers.items()}
            write_state(path, state)
            publishers[topic].publish(payload)
            finished = time.monotonic()
            value = state['forwarded'].setdefault(topic, {'count': 0, 'max_publish_call_seconds': 0,
                                                          'max_queue_wait_seconds': 0})
            value['count'] += 1
            value['max_publish_call_seconds'] = max(value['max_publish_call_seconds'], finished - started)
            value['max_queue_wait_seconds'] = max(value['max_queue_wait_seconds'], started - enqueued)
            value['last_forwarded_monotonic'] = finished
            state['in_flight'] = None
            write_state(path, state)
        state['status'] = 'stopping'
    except Exception as error:
        state.update(status='failed', error=str(error))
        raise
    finally:
        tracer = ExitTrace(path, state)
        try:
            teardown_ros(node, context, tracer.phase)
            tracer.phase('worker_return')
        except Exception as error:
            state.update(status='failed', teardown_error=str(error))
            tracer.phase('teardown_error')
            raise
    # Reached only when publication loop and ROS teardown both completed normally.
    # Avoid unrelated module/spawn finalizers after releasing all owned resources.
    exit_clean_worker(tracer)


class CameraProcess:
    def __init__(self, routes, domain, uri, path, target=publisher_loop):
        context = multiprocessing.get_context('spawn')  # Never fork initialized ROS state.
        self.queue = context.Queue(maxsize=1)
        self.stopping = context.Event()
        self.path = Path(path)
        self.enqueued = 0
        self.full_drops = 0
        self.forced = False
        self.closed = False
        self.close_started = None
        self.close_elapsed = None
        self.phase_at_force = None
        self.grace_exceeded = False
        self.phase_at_deadline = None
        self.acceptance_seconds = None
        self.observation_seconds = 0
        self.exit_observation = None
        self.process = context.Process(target=target, args=(routes, domain, uri, self.queue, self.stopping, str(path), os.getpid()),
                                       name='driveguard_camera_publish_worker')
        self.process.start()
        try:
            self.process_start_ticks = parse_stat(Path(f'/proc/{self.process.pid}/stat').read_text())['start_ticks']
        except (OSError, ValueError, IndexError):
            self.process_start_ticks = None

    def snapshot(self):
        try:
            worker = json.loads(self.path.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            worker = {'status': 'state_unavailable'}
        published = sum(value['count'] for value in worker.get('forwarded', {}).values())
        return {'policy': 'one pending; drop newest on full; discard unconfirmed items at shutdown',
                'enqueued': self.enqueued, 'queue_full_drops': self.full_drops,
                'enqueued_not_confirmed_published': max(0, self.enqueued - published),
                'forced_termination': self.forced, 'process_alive': self.process.is_alive(),
                'exitcode': self.process.exitcode, 'close_started_monotonic': self.close_started,
                'close_elapsed_seconds': self.close_elapsed, 'phase_at_force': self.phase_at_force,
                'grace_exceeded': self.grace_exceeded, 'phase_at_deadline': self.phase_at_deadline,
                'shutdown_acceptance_seconds': self.acceptance_seconds,
                'extra_observation_seconds': self.observation_seconds,
                'exit_observation': self.exit_observation,
                'worker': worker}

    def wait_ready(self, timeout=20):
        deadline = time.monotonic() + timeout
        while self.process.is_alive() and time.monotonic() < deadline:
            if self.snapshot()['worker'].get('status') == 'ready':
                return
            time.sleep(0.05)
        raise RuntimeError('Camera process failed to become ready: ' + str(self.snapshot()))

    def submit(self, topic, payload):
        if self.closed or not self.process.is_alive():
            raise RuntimeError('Camera process is not accepting work')
        accepted = enqueue_nowait(self.queue, (topic, payload, time.monotonic()))
        if accepted:
            self.enqueued += 1
        else:
            self.full_drops += 1
        return accepted

    def close(self, grace=2, observe=0):
        if self.closed:
            return
        self.closed = True
        observer = ProcessExitObserver(self.process.pid, expected_start_ticks=self.process_start_ticks)
        observer.start()
        self.close_started = time.monotonic()
        self.acceptance_seconds, self.observation_seconds = grace, observe
        self.stopping.set()
        self.process.join(timeout=grace)
        if self.process.is_alive():
            self.grace_exceeded = True
            self.phase_at_deadline = self.snapshot()['worker'].get('teardown_phase', 'not_in_teardown')
            if observe > 0:
                # Extra observation gathers evidence only: grace_exceeded stays a failure.
                self.process.join(timeout=observe)
        if self.process.is_alive():
            self.forced = True
            self.phase_at_force = self.snapshot()['worker'].get('teardown_phase', 'not_in_teardown')
            self.process.terminate()
            self.process.join(timeout=1)
        if self.process.is_alive():
            self.process.kill()
            self.process.join(timeout=1)
        # Do not wait for a feeder whose consumer was blocked/killed. Outstanding
        # items remain explicitly unconfirmed in the metrics, never counted delivered.
        self.queue.cancel_join_thread()
        self.queue.close()
        self.close_elapsed = time.monotonic() - self.close_started
        self.exit_observation = observer.close()
