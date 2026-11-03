# P1-04: separate model preparation from runtime qualification

**Current result:** P1-04 interface capture is complete. Car and pedestrian inference
matched across normal/opt-in paths for three synthetic images each (1e-5 tolerance).
Missing and truncated caches rebuilt from isolated copies; an incompatible batch
profile was rejected after validation/rebuild. Original model/cache hashes stayed
unchanged. Two integrated captures passed cleanup with the explicit overlays.
See [P1-04 acceptance](p1-04-acceptance.md) for current evidence and remaining baseline
limits. The preparation history below records intermediate states, not current gaps.

> **Note:** the one-off preparation/inspection scripts referenced in this history (for
> example `scripts/prepare_traffic_light_engines.sh` and the TensorRT cache tooling) were
> removed from version control after the work concluded; retrieve them from git history
> if needed.

## Preparation history

Inspection of run `autoware-bridge-20261101T212918021798Z` shows CenterPoint and
traffic-light classifier initialization in the two largest resident containers.
TensorRT logs include engine-building progress during the observation window.
This is evidence of preparation mixed with runtime observation, not proof that
engine building caused the camera worker's late exit.
The same runtime log also shows CenterPoint initializing its builder kernel library
before loading existing engines. Therefore cached models alone must not be assumed
to eliminate the large builder/library footprint; the next loaded measurement must
check both compilation activity and retained memory.

Read-only installed-source/cache inspection is retained in
`artifacts/phase1/map-consumer-source-inspection.txt`. Two CenterPoint tiny engines
existed (18127772 and 12030492 bytes); no traffic-light `.engine` file was present
at inspection. Cache existence alone does not establish successful inference.

The installed classifier launch files expose `build_only:=true` and explicitly
select the batch-6 car and pedestrian CNN models. The preparation helper runs
these sequentially on local ROS domain 44, with a 900-second limit per model,
without AWSIM or a full Autoware launch. It refuses a detected active diagnostic
stack/bridge. Generated model caches are the intended output; original model
weights, map parameters, firewall and RAM/swap settings are unchanged.

From the VS Code PowerShell terminal:

```powershell
wsl.exe -d Ubuntu-22.04 -u root --exec bash /mnt/c/Users/sanke/OneDrive/Documents/UFM_MSAI/CIS-553/Drivegaurd/scripts/prepare_traffic_light_engines.sh |
    Tee-Object -FilePath artifacts/phase1/traffic-light-engine-preparation.log
```

Inspect process exit and generated cache files before retrying loaded validation.
Successful preparation still requires verifying subsequent runtime engine loading,
inference readiness, memory use, sensor health and timely owned-process cleanup.
P1-04 remains ACTIVE and P1-05 deferred.

Initial preparation completed both engines (generation times 63.6588 and 63.7332
seconds); both classifier processes exited cleanly. The wrapper subsequently
reported a trailing `pe: command not found` because its file was edited while Bash
was executing it. A fresh invocation of the saved wrapper **passed, exit 0**:
two engine loads, two clean classifier exits, no engine-building progress messages,
and unchanged engine hashes. Both cached startups still report CPU +2774 MiB for
builder kernel-library initialization. Network-IO validation warnings remain in
the logs; no image inference was exercised.

Archived evidence: `artifacts/phase1/model-preparation-20261101T215653Z/manifest.json`,
both logs, inspected source excerpts and the verified helper versions. The manifest
hashes these files and records the initial wrapper error separately from the
successful cache check. Caches currently reside in the container model directory.

Next inspect TensorRT initialization order and whether its builder can be deferred
when a compatible engine is already cached, then measure the complete stack again.
This must preserve model precision, dimensions and runtime validation/fallbacks.

## Opt-in cached-engine experiment

`0002-tensorrt-cache-first.patch` adds an experimental
`DRIVEGUARD_TRT_CACHE_FIRST=1` path for FP16, non-DLA, non-layer-profiled models.
The constructor attempts version-checked deserialization before creating a builder.
Setup retains the existing requested tensor/profile validation and initializes the
original build path if those checks fail. Parsed-network/builder getters initialize
the builder on demand; existing cached execution state is retained. Truncated cache
headers are rejected before version-byte access. No public header or object layout
changes; the default switch is off.

Source pin: `c5c643e3c454ee79646a27f59f5d76fbac1e7471` for the original CPP blob.
The isolated library compiled at
`/tmp/driveguard-tensorrt-build-20261101T222235Z/install`; original install untouched.
SHA-256: `bace3eacdc9b885a2aada9d33c23e8f5c1c5e58d443bd9d5f5f2226ac31d9de2`.

The standalone comparison uses the same patched library with the switch off/on,
car/pedestrian models sequentially, a 120-second limit per case, and checks unchanged
engine hashes. `time_owned_command.py` measures Linux `RUSAGE_CHILDREN` maximum RSS
in a fresh measurement process; this is not summed concurrent memory. A first test
preflight and then a missing GNU `time` dependency stopped before classifier startup;
the corrected runner uses Python's standard library instead.

Comparison log: `artifacts/phase1/tensorrt-cache-overlay-check.log`.
This experiment is not enabled in setup.py or simulator launches. Image inference,
invalid-cache/profile rebuilds and full-stack resource/cleanup behavior must be
qualified before promotion.

### Standalone comparison result

All four cases passed (exit 0, no timeout):

| Classifier | Switch off: peak RSS KiB / seconds | Switch on: peak RSS KiB / seconds |
| --- | --- | --- |
| Car | 5010560 / 47.589 | 480116 / 2.988 |
| Pedestrian | 5093352 / 50.293 | 477652 / 1.875 |

Opt-in cases logged successful cached validation without builder initialization;
both engine hashes stayed unchanged. Evidence:
`artifacts/phase1/tensorrt-cache-check-20261101T223045Z`.
This single ordered startup comparison demonstrates a narrow memory/startup benefit
on this machine. It does not verify image inference, fallback correctness or the
full-stack camera-worker deadline. Those remain the next P1-04 gates.

Map investigation also found that `MapHeightFitter` queries the loader's
`enable_partial_load`; when enabled it requests a 50-metre radius and retains a
converted PCL cloud and XY search tree. Otherwise it subscribes to the whole cloud.
The requested radius does not itself prove how much data the map service returns.
Actual tile sizes and effective runtime parameters still need verification.
