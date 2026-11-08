import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

from check_autoware_bridge import baseline_core_inputs, main


ROOT = Path(__file__).resolve().parents[1]


class CaptureDeploymentTests(unittest.TestCase):
    def test_host_rejects_capture_outside_route_stage_before_any_runtime_work(self):
        with patch.object(sys, 'argv', ['bridge', '--build-manifest', 'unused.json', '--baseline-evidence']):
            with self.assertRaises(SystemExit) as error:
                main()
        self.assertEqual(error.exception.code, 2)

    def test_deployed_inputs_import_without_source_checkout(self):
        inputs = baseline_core_inputs(ROOT)
        self.assertIn('driveguard_core/capture.py', inputs)
        self.assertIn('driveguard_core/monitor.py', inputs)
        self.assertIn('driveguard_core/__init__.py', inputs)
        self.assertIn('driveguard_core/result.schema.json', inputs)
        with tempfile.TemporaryDirectory() as directory:
            deployed = Path(directory)
            (deployed / 'driveguard_core').mkdir()
            for relative, source in inputs.items():
                shutil.copyfile(source, deployed.joinpath(*relative.split('/')))
            environment = dict(os.environ)
            environment.pop('PYTHONPATH', None)
            code = (
                "from pathlib import Path; from driveguard_core.capture import BaselineCapture,save_capture; "
                "import driveguard_core; "
                "assert Path(driveguard_core.__file__).resolve().is_relative_to(Path.cwd()); "
                "report={}; save_capture(None,Path('baseline-evidence.json'),report); "
                "assert report['clock_origin_s'] is None"
            )
            subprocess.run([sys.executable, '-c', code], cwd=deployed, env=environment,
                           check=True, capture_output=True, text=True)
            self.assertTrue((deployed / 'baseline-evidence.json').is_file())


if __name__ == '__main__':
    unittest.main()
