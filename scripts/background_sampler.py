"""Single in-flight resource sample; polling never waits for the external probe."""

from concurrent.futures import Future
import threading
import time


class BackgroundSampler:
    def __init__(self, sample):
        self.sample = sample
        self.future = None
        self.thread = None
        self.closed = False
        self.submitted = 0
        self.skipped = 0

    def request(self):
        if self.closed or self.future is not None:
            self.skipped += 1
            return False
        requested = time.monotonic()
        self.future = Future()
        future = self.future

        def collect():
            started = time.monotonic()
            try:
                value = dict(self.sample())
            except Exception as error:
                value = {'error': str(error)}
            ended = time.monotonic()
            value.setdefault('monotonic', started)
            value.update(requested_monotonic=requested, collection_started_monotonic=started,
                         collection_finished_monotonic=ended, collection_seconds=ended - started)
            future.set_result(value)

        self.thread = threading.Thread(target=collect, name='driveguard_resource_sample', daemon=True)
        self.thread.start()
        self.submitted += 1
        return True

    def poll(self):
        if self.future is None or not self.future.done():
            return None
        value = self.future.result()
        self.future = None
        return value

    def status(self):
        return {'submitted': self.submitted, 'skipped_requests': self.skipped,
                'pending_result': self.future is not None, 'closed': self.closed,
                'thread_alive': bool(self.thread and self.thread.is_alive()),
                'scope': 'Background resource probe; Linux monotonic collection interval, not an instantaneous sample'}

    def close(self, timeout=6):
        self.closed = True
        if self.thread:
            self.thread.join(timeout=timeout)
        return self.status()
