import threading
import unittest

from background_sampler import BackgroundSampler


class BackgroundSamplerTests(unittest.TestCase):
    def test_blocked_probe_does_not_block_poll_or_queue_more_work(self):
        entered, release = threading.Event(), threading.Event()

        def sample():
            entered.set()
            release.wait()  # Cleanup always releases this event, including assertion failures.
            return {'memory': 'fixture'}

        sampler = BackgroundSampler(sample)
        self.addCleanup(sampler.close)
        self.addCleanup(release.set)
        self.assertTrue(sampler.request())
        self.assertTrue(entered.wait(2))
        self.assertIsNone(sampler.poll())
        self.assertFalse(sampler.request())
        self.assertTrue(sampler.close(timeout=0)['thread_alive'])
        release.set()
        self.assertFalse(sampler.close(timeout=2)['thread_alive'])
        result = sampler.poll()
        self.assertEqual(result['memory'], 'fixture')
        self.assertGreaterEqual(result['collection_finished_monotonic'], result['collection_started_monotonic'])

    def test_probe_exception_is_evidence_not_an_observer_exception(self):
        def sample():
            raise ValueError('probe failed')

        sampler = BackgroundSampler(sample)
        sampler.request()
        sampler.close(timeout=2)
        self.assertEqual(sampler.poll()['error'], 'probe failed')

    def test_new_request_requires_consuming_the_previous_result(self):
        sampler = BackgroundSampler(lambda: {'value': 1})
        self.addCleanup(sampler.close)
        sampler.request()
        sampler.thread.join(timeout=2)
        self.assertFalse(sampler.request())
        self.assertEqual(sampler.poll()['value'], 1)
        self.assertTrue(sampler.request())


if __name__ == '__main__':
    unittest.main()
