"""Windows/WSL baseline adapter using the qualified, guarded AD API harness."""

from dataclasses import asdict
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import uuid

from .cli import read_evidence
from .evaluator import RunEvidence, evaluate_run
from .perception import REQUIRED as FULL_PROFILE_TOPICS, CONTRACT_ID, MAX_AGE_S
from .results import build_result, save_result
from .runner import BaselineRunner
from .scenario import load_scenario


def digest(path):
    return "sha256:" + hashlib.sha256(Path(path).read_bytes()).hexdigest()


class GuardedAutowareAdapter:
    """Pinned reduced or full-perception baseline; no fault injection.

    The existing controller owns bounded readiness, automatic initialization,
    SetRoutePoints, ChangeOperationMode and emergency STOP. This adapter keeps the
    executable/configuration selection separate from the lifecycle and evaluator.
    """
    def __init__(self, root, profile, scenario, directory):
        self.root, self.profile, self.scenario, self.directory = root, profile, scenario, directory
        self.process = None
        self.output = None
        self.cancel = directory / "cancel.request"
        self.backend = directory / "backend"

    def docker(self, *args):
        return subprocess.run(["wsl.exe", "-d", self.profile["distro"], "-u", "root", "--exec", "docker", *args],
                              check=True, capture_output=True, text=True, timeout=60).stdout.strip()

    def prepare(self):
        profile = self.profile
        if (type(profile.get("schema_version")) is not int or profile["schema_version"] != 1
                or type(profile.get("startup_seconds")) is not int
                or not 30 <= profile["startup_seconds"] <= 300):
            raise ValueError("unsupported profile version or startup bound")
        if self.scenario.fault is not None or profile["profile"] not in (
                "camera-excluded-empty-road-v1", "full-perception-v1"):
            raise ValueError("unsupported fault-free baseline profile")
        if 'shared_camera' in profile and (type(profile['shared_camera']) is not bool
                or profile['profile'] != 'full-perception-v1'):
            raise ValueError('shared camera selection requires a full profile and boolean flag')
        if 'emergency_arbitration' in profile and (type(profile['emergency_arbitration']) is not bool
                or profile['profile'] != 'full-perception-v1'):
            raise ValueError('emergency arbitration selection requires a full profile and boolean flag')
        if profile.get('native_relay'):
            if profile['profile']!='full-perception-v1' or not profile.get('relay_reference_interfaces'):
                raise ValueError('native relay baseline requires the full profile and a frozen reference graph')
            actual = 'sha256:'+self.docker('exec', 'driveguard-dev', 'sha256sum', profile['native_relay']).split()[0]
            if actual!=profile.get('native_relay_sha256'):
                raise ValueError('native relay binary identity differs')
        for item in profile["inputs"]:
            if digest(self.root / item["path"]) != item["sha256"]:
                raise ValueError("input digest mismatch: " + item["path"])
        if profile.get('native_relay') and profile['relay_reference_interfaces'] not in {
                item['path'] for item in profile['inputs']}:
            raise ValueError('relay reference graph requires a verified input digest')
        if not {profile["route_candidate"], profile["build_manifest"]} <= {v["path"] for v in profile["inputs"]}:
            raise ValueError("route and build manifest require verified input digests")
        route = json.loads((self.root / profile["route_candidate"]).read_text())["candidate"]
        if asdict(self.scenario.initial_pose) != route["start"] or asdict(self.scenario.destination) != route["goal"]:
            raise ValueError("scenario poses do not match frozen route")
        if self.scenario.timeout_s != 60 or self.scenario.evaluation.max_observation_gap_s != 0.5:
            raise ValueError("guarded backend requires 60 s route timeout and 0.5 s evidence gap")
        image = self.docker("inspect", "--format", "{{.Image}}", "driveguard-dev")
        if image != profile["container_image"]:
            raise ValueError("container image identity mismatch")
        if profile.get('map_directory'):
            verify_map = '''import hashlib,json,sys
from pathlib import Path
p=Path(sys.argv[1]); blob=(p/'map-manifest.json').read_bytes(); m=json.loads(blob)
def digest(path): return hashlib.sha256(path.read_bytes()).hexdigest()
assert 'sha256:'+hashlib.sha256(blob).hexdigest()==sys.argv[2], 'map manifest changed'
assert m['ready_status']=='complete_tiled_map_verified' and m['status']=='all_source_records_byte_verified'
assert m['map_directory']==str(p) and m['source_points']==m['output_points']
assert sum(t['points'] for t in m['tiles'])==m['source_points']
assert digest(Path(m['source']))==m['source_sha256'], 'original map changed'
assert digest(p/'pointcloud_map_metadata.yaml')==m['metadata_sha256']
for name in ('lanelet2_map.osm','map_projector_info.yaml'):
 assert digest(p/name)==m[name+'_sha256'], 'companion map changed'
expected=set()
for t in m['tiles']:
 f=p/t['path']; assert f.parent==p/'pointcloud_map' and f.suffix=='.pcd'
 assert f not in expected, 'duplicate tile'; expected.add(f)
 assert digest(f)==t['sha256'], 'tile changed: '+str(f)
assert expected==set((p/'pointcloud_map').glob('*.pcd')), 'tile coverage changed'
print('complete map identity and all tiles verified')
'''
            self.docker('exec', 'driveguard-dev', 'python3', '-c', verify_map,
                        profile['map_directory'], profile['map_identity'])
        if profile.get('map_layout_overlay'):
            library = profile['map_layout_overlay'] + '/autoware_compare_map_segmentation/lib/libautoware_compare_map_segmentation.so'
            actual = 'sha256:' + self.docker('exec', 'driveguard-dev', 'sha256sum', library).split()[0]
            if actual != profile.get('map_layout_library_sha256'):
                raise ValueError('map-layout library differs from selected tested build')
        if profile['profile'] == 'full-perception-v1':
            if profile.get('perception_contract') != CONTRACT_ID:
                raise ValueError('full profile perception cadence contract is missing or unsupported')
            manifests = profile.get('model_manifests')
            if not isinstance(manifests, list) or len(manifests) < 2:
                raise ValueError('full profile requires verified model-input and engine-cache manifests')
            verify = '''import hashlib,json,sys
from pathlib import Path
for item in json.loads(sys.argv[1]):
 blob=Path(item['path']).read_bytes()
 if 'sha256:'+hashlib.sha256(blob).hexdigest()!=item['sha256']: raise RuntimeError('model manifest changed')
 for line in blob.decode().splitlines():
  expected,name=line.split(maxsplit=1)
  if hashlib.sha256(Path(name.strip().lstrip('*')).read_bytes()).hexdigest()!=expected:
   raise RuntimeError('model or engine changed: '+name)
print('model inputs and engine cache verified')
'''
            self.docker('exec', 'driveguard-dev', 'python3', '-c', verify, json.dumps(manifests))
        (self.directory / "profile.json").write_text(json.dumps(profile, indent=2), encoding="utf-8")

    def command(self):
        profile = self.profile
        command = [sys.executable, str(self.root / "scripts/check_autoware_bridge.py"),
                   "--build-manifest", str(self.root / profile["build_manifest"]),
                   "--distro", profile["distro"], "--autoware",
                   "--route-completion", "--baseline-evidence",
                   "--route-candidate", str(self.root / profile["route_candidate"]),
                   "--seconds", str(profile["startup_seconds"]), "--output-dir", str(self.backend),
                   "--cancel-file", str(self.cancel)]
        if profile["profile"] == "camera-excluded-empty-road-v1":
            command += ["--exclude-camera-image", "--empty-road-perception"]
        elif profile["profile"] == "full-perception-v1":
            command += ["--isolate-camera", "--raw-camera", "--require-full-perception"]
            if profile.get('shared_camera') is True:
                command += ['--shared-camera']
            if profile.get('emergency_arbitration') is True:
                command += ['--require-emergency-arbitration']
        else:
            raise ValueError("unsupported baseline profile")
        for key in ("pointcloud_overlay", "tensorrt_overlay", "map_layout_overlay"):
            if profile.get(key):
                command += ["--" + key.replace("_", "-"), profile[key]]
        if profile.get('map_directory'):
            command += ['--map-directory', profile['map_directory']]
        if profile.get('dds_config'):
            command += ['--dds-config', str(self.root / profile['dds_config'])]
        if profile.get("vector_map_heightfit") is True:
            command += ["--vector-map-heightfit"]
        if profile.get('record_rosbag') is True:
            command += ['--record-rosbag']
        if profile.get('visible_player') is True:
            command += ['--visible-player']
        if profile.get('window_video_ffmpeg'):
            command += ['--window-video-ffmpeg', str(self.root / profile['window_video_ffmpeg'])]
        if profile.get('window_capture_compat') is True:
            command += ['--window-capture-compat']
        if profile.get('native_relay'):
            command += ['--relay', '--native-relay', profile['native_relay'], '--relay-reference-interfaces',
                        str(self.root/profile['relay_reference_interfaces'])]
        return command

    def start(self):
        command = self.command()
        self.output = (self.directory / "console.log").open("w", encoding="utf-8")
        self.process = subprocess.Popen(command, cwd=self.root, stdout=self.output, stderr=subprocess.STDOUT,
                                        creationflags=subprocess.CREATE_NEW_PROCESS_GROUP if os.name == "nt" else 0)

    def poll(self):
        return self.process.poll()

    def finalize(self):
        if self.process.returncode:
            raise RuntimeError(f"guarded backend exited {self.process.returncode}")
        return self.backend

    def cleanup(self):
        if self.process is not None and self.process.poll() is None:
            self.cancel.touch()
            # Give the guarded controller time for STOP/emergency confirmation and
            # its supervisor time for scoped cleanup. Never kill a moving player
            # merely to turn a timeout into a successful result.
            self.process.wait(timeout=self.profile["startup_seconds"] + 180)
        if self.output is not None:
            self.output.close()


def run_baseline(root, profile_path, scenario_path, output_root):
    root = Path(root).resolve()
    profile_path, scenario_path = Path(profile_path).resolve(), Path(scenario_path).resolve()
    scenario = load_scenario(scenario_path)
    profile = json.loads(profile_path.read_text(encoding="utf-8"))
    if scenario.configuration_identity != digest(profile_path):
        raise ValueError("scenario configuration identity differs from selected profile")
    directory = Path(output_root).resolve() / ("baseline-" + uuid.uuid4().hex)
    directory.mkdir(parents=True, exist_ok=False)
    (directory / "scenario.yaml").write_bytes(scenario_path.read_bytes())
    sources = sorted((root / "scripts").glob("*.py")) + sorted((root / "scripts/launch").glob("*.sh"))
    sources += sorted((root / "scripts").glob("*.cpp")) + sorted((root / "scripts").glob("*.sh"))
    sources += sorted(path for path in (root/'scripts/native_relay').rglob('*') if path.is_file())
    sources += sorted(Path(__file__).parent.glob("*.py")) + sorted(Path(__file__).parent.glob("*.json"))
    source_hashes = {}
    for source in sources:
        relative = source.relative_to(root) if source.is_relative_to(root) else Path("installed-core") / source.name
        target = directory / "sources" / relative
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(source, target)
        source_hashes[str(relative)] = digest(target)
    (directory / "configuration-source.json").write_bytes(profile_path.read_bytes())
    from .comparison_capture import capture_environment
    (directory / "comparison-environment.json").write_text(
        json.dumps(capture_environment(profile, source_hashes), indent=2), encoding="utf-8")
    adapter = GuardedAutowareAdapter(root, profile, scenario, directory)
    runner = BaselineRunner(adapter, profile["startup_seconds"] + 180)
    runner.run()
    issues = [runner.error] if runner.error else []
    evidence = RunEvidence([], None, None, operator_aborted=runner.state.value == "aborted")
    origin = None
    backend = {}
    try:
        observed, _, collector_issues = read_evidence(adapter.backend / "baseline-evidence.json")
        report = json.loads((adapter.backend / "route-completion.json").read_text())
        backend = json.loads((adapter.backend / "report.json").read_text())
        evidence = observed
        origin = report.get("clock_origin_s")
        issues.extend(collector_issues)
        if backend.get("status") != "passed" or backend.get("player_stopped_by_check") is not True:
            issues.append("backend or player cleanup did not pass")
        if report.get("goal_completed") is not True or report.get("stop_confirmed") is not True:
            issues.append("independent goal or stopped cleanup not confirmed")
        proof = report.get('stop_proof', {})
        if (proof.get('contract') != 'fresh-post-request-stop-v1' or proof.get('confirmed') is not True
                or proof.get('reasons') != []):
            issues.append('fresh independent STOP proof missing or failed')
        if profile.get('native_relay'):
            if (report.get('relay_pre_engagement', {}).get('status')!='passed'
                    or backend.get('no_bypass_status')!='passed'
                    or backend.get('native_relay', {}).get('sha256sum', '').split()[:1]
                    !=[profile['native_relay_sha256'].removeprefix('sha256:')]):
                issues.append('native relay identity or graph guard did not pass')
        if profile.get('record_rosbag') and report.get('visual_recording', {}).get('status') != 'recorded':
            issues.append('requested visual replay bag did not finalize completely')
        if profile.get('shared_camera'):
            camera = json.loads((adapter.backend/'bridge.json').read_text()).get('camera_isolation', {})
            if camera.get('transport') != 'anonymous_shared_memory' or camera.get('shared_storage_released') is not True:
                issues.append('shared camera transport or storage cleanup was not confirmed')
        if profile.get('emergency_arbitration'):
            if (report.get('guarded_emergency_publisher_enabled') is not True
                    or report.get('emergency_pre_engagement', {}).get('status') != 'passed'
                    or report.get('emergency_stop_status', {}).get('status') != 'passed'):
                issues.append('emergency arbitration publisher/status gates were not confirmed')
        if profile.get('window_video_ffmpeg') and backend.get('window_video', {}).get('status') != 'recorded':
            issues.append('requested AWSIM window video did not finalize completely')
        if profile["profile"] == "full-perception-v1":
            required = FULL_PROFILE_TOPICS
            window = report.get('full_perception_active_window', {})
            if (report.get('require_full_perception') is not True or report.get('full_perception_issues')
                    or report.get('full_perception_contract') != CONTRACT_ID):
                issues.append('full perception enforcement was absent or reported errors')
            if not required <= window.keys() or any(
                    window[name].get('count', 0) == 0
                    or window[name].get('max_callback_gap_s', float('inf')) > MAX_AGE_S[name]
                    for name in required if name in window):
                issues.append('full perception output coverage is missing or exceeds its source-cadence bound')
            overlay = json.loads((adapter.backend / 'sensor-overlay.json').read_text())
            if overlay.get('empty_road_perception') is not False or overlay.get('traffic_light_recognition_override') is not None:
                issues.append('full perception launch disabled a required perception component')
    except (OSError, ValueError) as error:
        issues.append("evidence unavailable: " + str(error))
    if runner.state.value == "aborted":
        from dataclasses import replace
        evidence = replace(evidence, operator_aborted=True)
    manifest = dict(profile_sha256=digest(profile_path),
                    inputs={item["path"]: item["sha256"] for item in profile["inputs"]},
                    sources=source_hashes, python_version=sys.version,
                    backend_input_sha256=backend.get("input_sha256", {}),
                    backend_overlays={key: backend.get(key) for key in
                                      ("pointcloud_overlay", "tensorrt_overlay", "map_layout_overlay")},
                    container_image=profile["container_image"])
    manifest_path = directory / "software-manifest.json"
    manifest_path.write_text(json.dumps(manifest, sort_keys=True, indent=2), encoding="utf-8")
    (directory / "lifecycle.json").write_text(json.dumps(dict(state=runner.state.value, events=runner.events,
                                                            error=runner.error), indent=2), encoding="utf-8")
    artifacts = [dict(path=str(path.relative_to(directory)), sha256=digest(path))
                 for path in sorted(directory.rglob("*")) if path.is_file()]
    result = build_result(run_id=directory.name, scenario=scenario, evaluation=evaluate_run(scenario, evidence),
                          software_identity=digest(manifest_path), map_identity=profile["map_identity"],
                          clock_origin_s=origin, evidence_issues=issues, artifacts=artifacts)
    save_result(directory / "result.json", result)
    return directory, result
