"""Bounded thread handoff for potentially blocking ROS publication calls."""

from queue import Empty, Full, Queue
from threading import Event, Thread
import time


class BoundedPublishWorker:
    """Keep a receive callback nonblocking while retaining explicit loss/failure evidence."""

    def __init__(self, topic, publish, delivered, capacity):
        if capacity < 1:
            raise ValueError("capacity must be positive")
        self.topic = topic
        self._publish = publish
        self._delivered = delivered
        self._queue = Queue(maxsize=capacity)
        self._stop = Event()
        self._thread = Thread(target=self._run, name=f"publish:{topic}", daemon=True)
        self.accepted = 0
        self.overflow = 0
        self.error = None
        self.max_queue_size = 0
        self._thread.start()

    def submit(self, item):
        try:
            self._queue.put_nowait(item)
        except Full:
            self.overflow += 1
            return False
        self.accepted += 1
        self.max_queue_size = max(self.max_queue_size, self._queue.qsize())
        return True

    def _run(self):
        while not self._stop.is_set() or not self._queue.empty():
            try:
                item = self._queue.get(timeout=0.05)
            except Empty:
                continue
            try:
                started = time.monotonic()
                self._publish(item)
                self._delivered(item, started, time.monotonic())
            except Exception as error:  # surfaced by snapshot and the owning bridge
                self.error = repr(error)
                self._stop.set()
            finally:
                self._queue.task_done()

    def snapshot(self):
        return {
            "accepted": self.accepted,
            "overflow": self.overflow,
            "pending": self._queue.qsize(),
            "max_queue_size": self.max_queue_size,
            "thread_alive": self._thread.is_alive(),
            "error": self.error,
        }

    def close(self, timeout=2.0):
        self._stop.set()
        self._thread.join(timeout)
        return self.snapshot()
