# Offline scoring and reporting

This contribution adds a Python 3.10+ core for versioned scenarios, evidence
scoring, validated results and recorded-run comparison. The offline commands do
not require ROS, AWSIM, Docker or a GPU. PyYAML is the runtime dependency.

Detailed interfaces: [scenario contract](scenario-contract.md) and
[result contract](result-contract.md). Shared delivery is tracked under
[WBS 2.2](https://github.com/segurap/driveguard-env/issues/11); publication does not
qualify live producer integration or team acceptance.

The opt-in [baseline capture producer](baseline-evidence-capture.md) connects
shared controller truth to the offline evidence shape. Its tests are not live
acceptance, and the extended `run-baseline` host harness is still separate.

## Install and test

From the repository root, in your development virtual environment:

```text
python -m pip install -e src/driveguard_core
python -m pip install pytest
python -m pytest -q
```

Tests use illustrative fixtures and mock the live adapter. They do not qualify
actual vehicle behavior. The source package includes an optional Windows/WSL
adapter and ROS launch wrapper; using `run-baseline` requires a separately supplied
host harness, pinned profiles and simulator environment, which this contribution
does not provide.

## Try the offline pipeline

Create an `output` directory first, then run:

```text
python -m driveguard_core.cli validate-scenario src/driveguard_core/scenarios/baseline.yaml
python -m driveguard_core.cli evaluate src/driveguard_core/scenarios/baseline.yaml src/driveguard_core/fixtures/baseline.json --output output/result.json --run-id fixture-only --software-identity sha256:bbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbbb --map-identity sha256:cccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccccc --clock-origin-s 100
python -m driveguard_core.cli report output/result.json --output output/scorecard.md
```

Fixture positions and identities are illustrative. Baseline fault-response metrics
are N/A, not zero. Failed, invalid and aborted evidence retain their distinct
outcomes; operator intervention cannot establish autonomous success.

## Results and artifact integrity

The bundled result schema validates provenance, configuration, fault timing,
metrics, units, evidence quality, outcome and artifact references. JSON writes are
deterministic and atomic. Duplicate fields, non-finite values and contradictory
results are rejected. Artifact verification streams SHA-256 hashes and rejects
missing files, duplicate paths and paths outside the run directory:

```text
python -m driveguard_core.cli verify-artifacts run/result.json --output output/artifact-audit.json
```

Paths are relative to the result directory unless `--root` is supplied. The
illustrative fixture has no retained artifact manifest, so its audit deliberately
fails. A matching hash proves integrity, not the correctness of an observation.

## Recorded A/B comparisons

```text
python -m driveguard_core.cli compare run-a/result.json run-b/result.json --verify-artifacts --output output/comparison.md
python -m driveguard_core.cli compare run-a/result.json run-b/result.json --verify-artifacts --format csv --output output/comparison.csv
```

Comparison requires matching scenario/seed/route/fault/criteria and map identities,
distinct run IDs and configurations, complete scored evidence and artifacts.
Unreviewed pairs require identical full software identities. Non-comparable pairs
retain diagnostic values and reasons but suppress metric differences.

For collectors retaining exact profile, environment, software and complete truth
clock snapshots, `prepare-review` assembles result-bound review JSON. `compare
--review` verifies artifact bytes automatically. It checks environment identities,
configuration hashes, exact allowed JSON-pointer changes, clock gaps and stable
session/epoch. Lists count as whole-value changes. Hardware inventory is
collector-supplied, not an independent hardware attestation.

```text
python -m driveguard_core.cli prepare-review run-a/result.json run-b/result.json --allowed-change /mrm/enabled --output output/review.json
python -m driveguard_core.cli compare run-a/result.json run-b/result.json --review output/review.json --format json --output output/comparison.json
```

The pointer above is illustrative; use actual configuration keys. A reviewed
software difference is accepted only when normalized manifests match after
removing **only `profile_sha256`**. Code, pinned inputs, backend inputs, container,
Python, overlays and unknown fields remain significant. Original identities are
preserved; missing collector evidence is never fabricated for historical runs.

## Exit codes and limits

Evaluation: 0 passed, 1 failed, 2 invalid, 3 aborted, 4 input/I/O error.
Reports: 0 written, 4 error. Artifact audit: 0 verified, 1 audit failed, 4 error.
Comparison/review preparation: 0 accepted, 2 mismatch with diagnostic output,
4 contract/I/O error. Argparse usage errors also return 2.

This contribution provides offline implementation and tests. Live fault injection,
criteria calibration, recovery qualification, actual A/B experiments and repeatability
are not established by the fixtures or implementation tests.
