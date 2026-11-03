"""A transient Windows progress-file lock must not kill console heartbeat."""

import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

spec = importlib.util.spec_from_file_location('driveguard_setup', Path(__file__).resolve().parents[1] / 'setup.py')
setup = importlib.util.module_from_spec(spec)
spec.loader.exec_module(setup)


class ProgressTests(unittest.TestCase):
    def test_console_safe_replaces_unencodable_subprocess_output(self):
        self.assertEqual(setup.console_safe('ok \ufffd\n', 'ascii'), 'ok ?\n')

    def test_locked_replace_preserves_previous_snapshot_then_recovers(self):
        with tempfile.TemporaryDirectory() as directory:
            progress = setup.Progress(Path(directory), 1)
            path = Path(directory) / 'progress.json'
            path.write_text('{"status": "previous"}')
            with patch.object(Path, 'replace', side_effect=PermissionError('file locked')):
                self.assertFalse(progress.publish_progress(progress.snapshot()))
            self.assertEqual(json.loads(path.read_text())['status'], 'previous')
            self.assertIn('file locked', progress.progress_file_error)
            self.assertTrue(progress.publish_progress(progress.snapshot()))
            self.assertIsNone(progress.progress_file_error)
            self.assertIsNone(json.loads(path.read_text())['progress_file_error'])

    def test_console_and_final_heartbeat_survive_persistent_write_failure(self):
        with tempfile.TemporaryDirectory() as directory:
            progress = setup.Progress(Path(directory), 1)
            progress.render = Mock()
            progress.stopped.set()
            with patch.object(Path, 'replace', side_effect=PermissionError('file locked')):
                progress.heartbeat()
            self.assertEqual(progress.render.call_count, 2)
            self.assertIn('file locked', progress.progress_file_error)


if __name__ == '__main__':
    unittest.main()
