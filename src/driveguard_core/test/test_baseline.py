from copy import deepcopy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import Mock, patch

import yaml

from driveguard_core.baseline import GuardedAutowareAdapter, digest, run_baseline
from driveguard_core.monitor import TruthMonitor
from driveguard_core.results import load_result
from driveguard_core.runner import BaselineRunner, State
from test_scenario import valid_scenario


FRAME = json.loads((Path(__file__).resolve().parents[1] / "fixtures/truth-frame.json").read_text())


class MonitorTests(unittest.TestCase):
    def monitor(self):
        monitor = TruthMonitor()
        monitor.observe(deepcopy(FRAME), 1)
        self.assertFalse(monitor.issues)
        return monitor

    def test_truth_source_produces_run_relative_ground_truth(self):
        monitor = self.monitor()
        frame = deepcopy(FRAME)
        frame["sequence"] += 1
        frame["stamp_sec"] += 0
        frame["stamp_nanosec"] += 10000000
        monitor.observe(frame, 1.01)
        self.assertFalse(monitor.issues)
        self.assertAlmostEqual(monitor.observations[1]["timestamp_s"], .01)
        self.assertFalse(monitor.collision)
        self.assertEqual(monitor.observations[0]["speed_mps"], 0)

    def test_unknown_collision_clock_reset_gap_and_epoch_change_invalidate(self):
        for update in ({"contact_query_complete": False}, {"epoch": 1},
                       {"schema_version": True}, {"session_id": 1}, {"collision_policy_id": "unknown"},
                       {"stamp_sec": FRAME["stamp_sec"] + 1}, {"sequence": FRAME["sequence"] - 1},
                       {"collision_seen_in_epoch": None}):
            with self.subTest(update=update):
                monitor = self.monitor()
                frame = deepcopy(FRAME)
                frame["sequence"] += 1
                frame["stamp_nanosec"] += 10000000
                frame.update(update)
                monitor.observe(frame, 1.01)
                self.assertTrue(monitor.issues)
                self.assertEqual(len(monitor.observations), 1)
                self.assertEqual(len(monitor.clock_trace), 1)

    def test_collision_is_latched_and_staleness_detected(self):
        monitor = TruthMonitor()
        frame = deepcopy(FRAME)
        frame["collision_seen_in_epoch"] = True
        monitor.observe(frame, 1)
        self.assertTrue(monitor.collision)
        monitor.check_stale(2)
        self.assertTrue(monitor.issues)

    def test_clock_regression_detected(self):
        monitor = self.monitor()
        monitor.clock(1)
        monitor.clock(.9)
        self.assertTrue(monitor.issues)


class FakeAdapter:
    def __init__(self, failing=None, exception=RuntimeError):
        self.calls = []
        self.failing = failing
        self.exception = exception
        self.polls = 0

    def action(self, name):
        self.calls.append(name)
        if name == self.failing:
            raise self.exception(name)

    def prepare(self):
        self.action("prepare")

    def start(self):
        self.action("start")

    def poll(self):
        self.action("poll")
        self.polls += 1
        return 0 if self.polls > 2 else None

    def finalize(self):
        self.action("finalize")
        return "evidence"

    def cleanup(self):
        self.action("cleanup")


class RunnerTests(unittest.TestCase):
    def test_arbitration_profile_uses_dedicated_guarded_publisher_flag(self):
        profile = dict(profile='full-perception-v1', build_manifest='player.json', route_candidate='route.json',
                       distro='Ubuntu-22.04', startup_seconds=300, emergency_arbitration=True)
        command = GuardedAutowareAdapter(Path('.'), profile, None, Path('run')).command()
        assert '--require-emergency-arbitration' in command
        profile['emergency_arbitration'] = False
        assert '--require-emergency-arbitration' not in GuardedAutowareAdapter(Path('.'), profile, None, Path('run')).command()
    def test_shared_camera_is_selected_only_by_explicit_full_profile_option(self):
        profile = dict(profile='full-perception-v1', build_manifest='player.json', route_candidate='route.json',
                       distro='Ubuntu-22.04', startup_seconds=300)
        self.assertNotIn('--shared-camera', GuardedAutowareAdapter(Path('.'), profile, None, Path('run')).command())
        profile['shared_camera'] = True
        command = GuardedAutowareAdapter(Path('.'), profile, None, Path('run')).command()
        for flag in ('--shared-camera', '--raw-camera', '--isolate-camera', '--require-full-perception'):
            self.assertIn(flag, command)

    def test_native_baseline_retains_full_guards_and_selects_reference(self):
        profile = dict(profile='full-perception-v1', build_manifest='player.json', route_candidate='route.json',
                       distro='Ubuntu-22.04', startup_seconds=300, native_relay='/tmp/native/build/relay-native',
                       relay_reference_interfaces='accepted/startup.json')
        command = GuardedAutowareAdapter(Path('.'), profile, None, Path('new-run')).command()
        for flag in ('--relay', '--native-relay', '--relay-reference-interfaces', '--route-completion',
                     '--baseline-evidence', '--require-full-perception', '--isolate-camera', '--raw-camera'):
            self.assertIn(flag, command)
        self.assertEqual(command[command.index('--native-relay')+1], profile['native_relay'])

    def test_full_profile_command_keeps_camera_and_object_detection_enabled(self):
        profile = dict(profile='full-perception-v1', build_manifest='player.json', route_candidate='route.json',
                       distro='Ubuntu-22.04', startup_seconds=300, pointcloud_overlay='/tmp/pointcloud',
                       tensorrt_overlay='/tmp/trt', vector_map_heightfit=True,
                       map_directory='/tmp/driveguard-tiled-map-test/map', dds_config='config/dds/full.xml')
        adapter = GuardedAutowareAdapter(Path('.'), profile, None, Path('new-run'))
        command = adapter.command()
        self.assertIn('--require-full-perception', command)
        self.assertIn('--raw-camera', command)
        self.assertIn('--pointcloud-overlay', command)
        self.assertEqual(command[command.index('--map-directory') + 1], profile['map_directory'])
        self.assertEqual(command[command.index('--dds-config') + 1], str(Path('config/dds/full.xml')))
        self.assertNotIn('--empty-road-perception', command)
        self.assertNotIn('--exclude-camera-image', command)
        profile.update(record_rosbag=True, visible_player=True, window_video_ffmpeg='tools/ffmpeg.exe')
        recorded = adapter.command()
        self.assertIn('--record-rosbag', recorded)
        self.assertIn('--visible-player', recorded)
        self.assertEqual(recorded[recorded.index('--window-video-ffmpeg')+1], str(Path('tools/ffmpeg.exe')))
        for key in ('record_rosbag', 'visible_player', 'window_video_ffmpeg'):
            profile.pop(key)
        profile['profile'] = 'camera-excluded-empty-road-v1'
        command = adapter.command()
        self.assertIn('--empty-road-perception', command)
        self.assertIn('--exclude-camera-image', command)
        self.assertNotIn('--require-full-perception', command)

    def test_one_command_persists_scored_result_and_source_provenance(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            (root / "scripts").mkdir()
            profile = root / "profile.json"
            profile.write_text(json.dumps(dict(profile='camera-excluded-empty-road-v1', startup_seconds=30,
                                              inputs=[], container_image="sha256:" + "a" * 64,
                                              map_identity="sha256:" + "c" * 64)), encoding="utf-8")
            data = valid_scenario()
            data["configuration_identity"] = digest(profile)
            scenario = root / "scenario.yaml"
            scenario.write_text(yaml.safe_dump(data), encoding="utf-8")

            def adapter_factory(repo, profile, scenario, output):
                adapter = Mock()
                adapter.backend = output / "backend"
                adapter.backend.mkdir()
                evidence = Path(__file__).resolve().parents[1] / "fixtures/baseline.json"
                (adapter.backend / "baseline-evidence.json").write_bytes(evidence.read_bytes())
                (adapter.backend / "route-completion.json").write_text(json.dumps(
                    dict(clock_origin_s=100, goal_completed=True, stop_confirmed=True,
                         stop_proof=dict(contract='fresh-post-request-stop-v1', confirmed=True, reasons=[]))), encoding="utf-8")
                (adapter.backend / "report.json").write_text(json.dumps(
                    dict(status="passed", player_stopped_by_check=True)), encoding="utf-8")
                adapter.poll.return_value = 0
                return adapter

            with patch("driveguard_core.baseline.GuardedAutowareAdapter", side_effect=adapter_factory), \
                    patch("driveguard_core.comparison_capture.capture_environment",
                          return_value=dict(schema_version=1, status="incomplete", issues=["test fixture"])):
                path, result = run_baseline(root, profile, scenario, root / "runs")
            self.assertEqual(result["outcome"], "passed")
            self.assertEqual(load_result(path / "result.json"), result)
            self.assertEqual((path / "configuration-source.json").read_bytes(), profile.read_bytes())
            self.assertTrue((path / "comparison-environment.json").is_file())
            manifest = json.loads((path / "software-manifest.json").read_text())
            self.assertTrue(manifest["sources"])
            for relative, expected in manifest["sources"].items():
                self.assertEqual(digest(path / "sources" / relative), expected)

    def test_unbounded_or_invalid_timeout_is_rejected(self):
        for timeout in (0, -1, True, float("nan"), float("inf"), "1"):
            with self.subTest(timeout=timeout), self.assertRaises(ValueError):
                BaselineRunner(FakeAdapter(), timeout)

    def runner(self, adapter, timeout=1):
        self.now = 0
        def sleep(seconds):
            self.now += seconds
        return BaselineRunner(adapter, timeout, clock=lambda: self.now, sleep=sleep)

    def test_complete_lifecycle_and_single_use(self):
        adapter = FakeAdapter()
        runner = self.runner(adapter)
        self.assertEqual(runner.run(), "evidence")
        self.assertEqual(runner.state, State.DONE)
        self.assertEqual(adapter.calls[-1], "cleanup")
        with self.assertRaises(ValueError):
            runner.run()

    def test_every_failure_path_cleans_up(self):
        for action in ("prepare", "start", "poll", "finalize", "cleanup"):
            with self.subTest(action=action):
                adapter = FakeAdapter(action)
                runner = self.runner(adapter)
                runner.run()
                self.assertEqual(runner.state, State.ERROR)
                self.assertIn("cleanup", adapter.calls)

    def test_timeout_and_abort_cleanup(self):
        runner = self.runner(FakeAdapter(), timeout=.05)
        runner.run()
        self.assertEqual(runner.state, State.ERROR)
        self.assertIn("deadline", runner.error)
        adapter = FakeAdapter("poll", KeyboardInterrupt)
        runner = self.runner(adapter)
        runner.run()
        self.assertEqual(runner.state, State.ABORTED)
        self.assertIn("cleanup", adapter.calls)
