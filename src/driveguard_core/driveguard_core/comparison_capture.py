"""Retain bounded host/runtime snapshots and assemble reviews from run collectors."""

import csv
import hashlib
import math
import os
import platform
import subprocess
import sys
from pathlib import Path

from .artifacts import verify_artifacts
from .comparison_review import identity, read_review, result_identity
from .results import load_result
from .runtime_identity import inspect_software


def capture_environment(profile, source_hashes):
    hardware = dict(system=platform.system(), machine=platform.machine(), processor=platform.processor(),
                    logical_cpu_count=os.cpu_count())
    runtime = dict(platform=platform.platform(), python=sys.version, container_image=profile["container_image"],
                   source_hashes=source_hashes)
    issues = []
    try:
        output = subprocess.run(
            ["nvidia-smi", "--query-gpu=name,uuid,memory.total,driver_version", "--format=csv,noheader"],
            capture_output=True, text=True, check=True, timeout=10).stdout
        rows = sorted([[value.strip() for value in row] for row in csv.reader(output.splitlines())])
        if not rows or any(len(row) != 4 or any(not value for value in row) for row in rows):
            raise ValueError("GPU inventory is missing or malformed")
        hardware["gpus"] = [dict(name=row[0], uuid=row[1], memory=row[2]) for row in rows]
        runtime["gpu_drivers"] = [row[3] for row in rows]
    except (OSError, subprocess.SubprocessError, ValueError) as error:
        issues.append("GPU inventory unavailable: " + str(error))
    if not hardware["processor"] or not hardware["logical_cpu_count"]:
        issues.append("CPU inventory incomplete")
    return dict(schema_version=1, status="incomplete" if issues else "captured", issues=issues,
                hardware=hardware, runtime=runtime,
                environment=dict(hardware_identity=identity(hardware), runtime_identity=identity(runtime)),
                scope="Host inventory only; excludes RAM/WSL allocation, live utilization and container-internal state")


def prepare_review(left_path, right_path, allowed_changes):
    review = dict(schema_version=1, allowed_changes=allowed_changes, configuration_sources={}, software_sources={})
    for side, path in (("a", Path(left_path)), ("b", Path(right_path))):
        result = load_result(path)
        audit = verify_artifacts(result, path.parent)
        if audit["status"] != "passed":
            raise ValueError(f"{side}: cannot prepare review from failed artifact audit")
        required = {"configuration-source.json", "comparison-environment.json", "backend/comparison-clock.json",
                    "software-manifest.json", "backend/baseline-evidence.json"}
        recorded = {item["path"].replace("\\", "/") for item in result["artifacts"]}
        if not required <= recorded:
            raise ValueError(f"{side}: collector snapshots missing from verified manifest")
        environment = read_review(path.parent / "comparison-environment.json")
        if (not isinstance(environment, dict) or type(environment.get("schema_version")) is not int
                or environment.get("schema_version") != 1 or environment.get("status") != "captured"
                or not isinstance(environment.get("hardware"), dict)
                or not isinstance(environment.get("runtime"), dict)
                or environment.get("issues") != []
                or environment.get("environment") != dict(hardware_identity=identity(environment.get("hardware")),
                                                          runtime_identity=identity(environment.get("runtime")))):
            raise ValueError(f"{side}: environment capture incomplete or inconsistent")
        software = read_review(path.parent / "software-manifest.json")
        if not isinstance(software, dict):
            raise ValueError(f"{side}: software manifest must be an object")
        if "sha256:" + hashlib.sha256((path.parent / "software-manifest.json").read_bytes()).hexdigest() != \
                result["provenance"]["software_identity"]:
            raise ValueError(f"{side}: software manifest differs from result identity")
        software_source = (path.parent / "software-manifest.json").read_bytes().decode("utf-8")
        inspect_software(software_source, result)
        review["software_sources"][side] = software_source
        if (environment["runtime"].get("source_hashes") != software.get("sources")
                or environment["runtime"].get("container_image") != software.get("container_image")):
            raise ValueError(f"{side}: environment source/container identity differs from software manifest")
        source = (path.parent / "configuration-source.json").read_bytes().decode("utf-8")
        review["configuration_sources"][side] = source
        review["configuration_" + side] = read_review(path.parent / "configuration-source.json")
        review["environment_" + side] = environment["environment"]
        review["clock_" + side] = read_review(path.parent / "backend/comparison-clock.json")
        evidence = read_review(path.parent / "backend/baseline-evidence.json")
        if not isinstance(evidence, dict) or not isinstance(evidence.get("observations"), list):
            raise ValueError(f"{side}: collected evidence requires observations")
        observations = evidence.get("observations", [])
        frames = review["clock_" + side]
        if (not isinstance(frames, list) or len(frames) != len(observations)
                or result["clock"]["origin_s"] is None):
            raise ValueError(f"{side}: clock trace does not cover collected observations")
        for frame, observation in zip(frames, observations):
            try:
                agrees = math.isclose(frame["stamp_s"], result["clock"]["origin_s"] + observation["timestamp_s"],
                                      rel_tol=0, abs_tol=1e-6)
            except (TypeError, KeyError):
                agrees = False
            if not agrees:
                raise ValueError(f"{side}: clock trace differs from observation timestamps")
        review["result_" + side] = result_identity(result)
    return review
