"""ROS-free queue and owned-process lifecycle checks for camera isolation."""

from pathlib import Path
from queue import Queue
import tempfile
import time
import unittest
from unittest.mock import Mock, patch

from camera_publish_worker import CameraProcess, ExitTrace, camera_payload, enqueue_nowait, teardown_ros, write_state, exit_clean_worker


def blocked_child(routes, domain, uri, queue, stopping, path, owner_pid):
    write_state(path, {'status': 'ready', 'forwarded': {}})
    time.sleep(60)  # Simulates a native publish call that ignores cooperative stop.


def cooperative_child(routes, domain, uri, queue, stopping, path, owner_pid):
    write_state(path, {'status': 'ready', 'forwarded': {}})
    stopping.wait()
    write_state(path, {'status': 'stopped', 'forwarded': {}})


def late_child(routes, domain, uri, queue, stopping, path, owner_pid):
    write_state(path, {'status': 'ready', 'forwarded': {}})
    stopping.wait()
    write_state(path, {'status': 'stopping', 'forwarded': {}, 'teardown_phase': 'fixture_worker_return'})
    time.sleep(0.15)
    write_state(path, {'status': 'stopped', 'forwarded': {}, 'teardown_phase': 'fixture_exit'})


class CameraWorkerTests(unittest.TestCase):
    def test_clean_exit_closes_trace_before_requesting_process_exit(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch('camera_publish_worker.faulthandler.dump_traceback_later'), \
                patch('camera_publish_worker.faulthandler.cancel_dump_traceback_later'), \
                patch('camera_publish_worker.atexit.register'):
            state = {'status': 'stopping'}
            tracer = ExitTrace(Path(directory)/'state.json', state)
            tracer.phase('worker_return')
            def observe_exit(code):
                self.assertEqual(code, 0)
                self.assertTrue(tracer.log.closed)
                self.assertTrue(tracer.finished)
                self.assertEqual(state['teardown_phase'], 'clean_process_exit_requested')
                self.assertEqual(state['status'], 'stopped')
            exit_clean_worker(tracer, observe_exit)

    def test_failed_or_incomplete_worker_cannot_request_success_exit(self):
        for state in ({'status': 'failed', 'teardown_phase': 'worker_return'},
                      {'status': 'stopping', 'teardown_phase': 'node_destroy'}):
            tracer = Mock(state=state)
            terminate = Mock()
            with self.assertRaises(RuntimeError):
                exit_clean_worker(tracer, terminate)
            terminate.assert_not_called()

    def test_exit_trace_remains_armed_after_worker_return(self):
        with tempfile.TemporaryDirectory() as directory, \
                patch('camera_publish_worker.faulthandler.dump_traceback_later') as arm, \
                patch('camera_publish_worker.faulthandler.cancel_dump_traceback_later') as cancel, \
                patch('camera_publish_worker.atexit.register') as register:
            state = {'status': 'stopping'}
            trace = ExitTrace(Path(directory) / 'state.json', state)
            try:
                trace.phase('worker_return')
                cancel.assert_not_called()
                self.assertFalse(trace.log.closed)
                arm.assert_called_once()
                register.assert_called_once()
            finally:
                trace.finish()
            cancel.assert_called_once()
            self.assertTrue(trace.log.closed)
            self.assertEqual(state['teardown_phase'], 'trace_log_closed')
            self.assertEqual(state['status'], 'stopped')

    def test_natural_late_exit_still_exceeds_acceptance(self):
        worker = self.make_worker(late_child)
        worker.close(grace=0.01, observe=2)
        state = worker.snapshot()
        self.assertTrue(state['grace_exceeded'])
        self.assertFalse(state['forced_termination'])
        self.assertEqual(state['exitcode'], 0)
        self.assertEqual(state['shutdown_acceptance_seconds'], 0.01)

    def test_teardown_records_the_operation_before_calling_it(self):
        phases = []
        node, context = Mock(), Mock()
        node.destroy_node.side_effect = lambda: self.assertEqual(phases[-1], 'node_destroy')
        context.try_shutdown.side_effect = lambda: self.assertEqual(phases[-1], 'context_shutdown')
        teardown_ros(node, context, phases.append)
        self.assertEqual(phases[-1], 'ros_teardown_complete')

    def test_failed_teardown_does_not_report_completion(self):
        phases = []
        node, context = Mock(), Mock()
        node.destroy_node.side_effect = RuntimeError('teardown failed')
        with self.assertRaises(RuntimeError):
            teardown_ros(node, context, phases.append)
        self.assertNotIn('ros_teardown_complete', phases)
        context.try_shutdown.assert_not_called()

    def test_raw_payload_is_identical_and_serializer_is_never_called(self):
        payload = b'\x00\x01\x00\x00\x00\xffarbitrary-cdr-content'
        serializer = Mock(side_effect=AssertionError('Raw camera must not reserialize'))
        self.assertIs(camera_payload(payload, True, serializer), payload)
        serializer.assert_not_called()

    def test_invalid_raw_payload_does_not_silently_fall_back_to_serialization(self):
        serializer = Mock()
        with self.assertRaises(TypeError):
            camera_payload(bytearray(b'not-immutable-bytes'), True, serializer)
        serializer.assert_not_called()

    def test_typed_comparison_mode_uses_the_supplied_serializer(self):
        message = object()
        serializer = Mock(return_value=b'original-serialization')
        self.assertEqual(camera_payload(message, False, serializer), b'original-serialization')
        serializer.assert_called_once_with(message)

    def make_worker(self, target):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        worker = CameraProcess([], 43, '', Path(temporary.name) / 'camera-worker.json', target=target)
        self.addCleanup(worker.close, 0.05)
        worker.wait_ready(timeout=10)
        return worker

    def test_full_queue_keeps_pending_item_and_rejects_newest(self):
        queue = Queue(maxsize=1)
        self.assertTrue(enqueue_nowait(queue, b'older'))
        self.assertFalse(enqueue_nowait(queue, b'newer'))
        self.assertEqual(queue.get_nowait(), b'older')

    def test_blocked_child_does_not_block_submission_and_is_terminated(self):
        worker = self.make_worker(blocked_child)
        self.assertTrue(worker.submit('/camera', b'one'))
        self.assertFalse(worker.submit('/camera', b'two'))
        worker.close(grace=0.05)
        state = worker.snapshot()
        self.assertFalse(state['process_alive'])
        self.assertTrue(state['forced_termination'])
        self.assertEqual(state['queue_full_drops'], 1)
        self.assertEqual(state['enqueued_not_confirmed_published'], 1)

    def test_cooperative_shutdown_is_distinct_from_forced_cleanup(self):
        worker = self.make_worker(cooperative_child)
        worker.close(grace=2)
        state = worker.snapshot()
        self.assertFalse(state['process_alive'])
        self.assertFalse(state['forced_termination'])
        self.assertEqual(state['worker']['status'], 'stopped')
        self.assertEqual(worker.process.exitcode, 0)
        worker.close()  # Idempotent cleanup.


if __name__ == '__main__':
    unittest.main()
