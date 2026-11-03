import threading
import unittest

from bounded_publish_worker import BoundedPublishWorker


class BoundedPublishWorkerTests(unittest.TestCase):
    def test_delivers_queued_item(self):
        delivered = []
        worker = BoundedPublishWorker("/topic", delivered.append, lambda *_: None, 2)
        self.assertTrue(worker.submit("sample"))
        state = worker.close()
        self.assertEqual(delivered, ["sample"])
        self.assertEqual(state["overflow"], 0)
        self.assertFalse(state["thread_alive"])

    def test_reports_overflow_without_blocking_submitter(self):
        release = threading.Event()
        entered = threading.Event()

        def blocked(_):
            entered.set()
            release.wait(1)

        worker = BoundedPublishWorker("/topic", blocked, lambda *_: None, 1)
        self.assertTrue(worker.submit(1))
        self.assertTrue(entered.wait(1))
        self.assertTrue(worker.submit(2))
        self.assertFalse(worker.submit(3))
        release.set()
        state = worker.close()
        self.assertEqual(state["overflow"], 1)

    def test_surfaces_publish_error(self):
        called = threading.Event()

        def fail(_):
            called.set()
            raise RuntimeError("publish failed")

        worker = BoundedPublishWorker("/topic", fail, lambda *_: None, 1)
        self.assertTrue(worker.submit(1))
        self.assertTrue(called.wait(1))
        state = worker.close()
        self.assertIn("publish failed", state["error"])


if __name__ == "__main__":
    unittest.main()
