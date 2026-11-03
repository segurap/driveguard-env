# P1-04 completion record

**DONE: interface characterization.** Phase 1 as a whole is not complete.
The task's acceptance is to capture topic/service/message types, QoS, frames, units,
clock behavior and AD API commands in [runtime-interfaces.md](runtime-interfaces.md).
Successful localization/driving is P1-06; independent scoring truth is P1-05.

> **Note:** one-off evidence-review scripts referenced below (for example
> `scripts/review_p104_evidence.py`) were removed from version control after acceptance;
> retrieve them from git history if the evidence needs re-review.

| Acceptance item | Reviewed evidence |
| --- | --- |
| Bounded integrated launch and cleanup | Run `autoware-bridge-20261101T233907283677Z` passed; 175 total / 171 new nodes; no live owned stack processes remained and player stopped |
| Cloud compatibility | Isolated library verified; 1223 nonempty clouds with valid layout, zero invalid layouts |
| Camera worker lifecycle | Natural exit 1.8911 s, original limit 2 s, exit 0, no forced termination |
| Topic endpoints and QoS | 61 topics in `startup.json.runtime_interfaces` |
| Nested API types and error constants | 27 services and 21 nested message schemas in `p104-interfaces.json`; source-backed preconditions documented |
| Effective simulation time | Live parameter responses true on all 12 queried sensor/localization nodes |
| Clock contract | Advancing simulation stamps, zero backwards steps; repeated startup zero stamps and fresh-player epoch reset captured; no advertised pause/reset API, live UI pause/resume untested |
| Frames, units and payload metadata | Nine sampled streams; direct camera image/info and extended-cloud sample in `windows-wsl-dds-20261101T235229790385Z/topics.json`; SI/vendor units documented |
| Observer-gap characterization | Dedicated trace matches all 5383 received IMU payloads exactly to bridge records; see timing notes below |
| Runtime input identity | Every deployed script/configuration hash matches the input manifest and `used-inputs.tgz` |
| TensorRT intervention checks | Car/pedestrian image outputs match across modes within 1e-5; missing/truncated caches rebuild in temporary copies; incompatible profile rejected |

Reproduce the capture review in VS Code PowerShell:

```powershell
.\.venv\Scripts\python.exe scripts/review_p104_evidence.py `
    --run-directory artifacts/phase1/autoware-bridge-20261101T233907283677Z `
    --payload-directory artifacts/phase1/windows-wsl-dds-20261101T235229790385Z
```

Result: [p104-review.json](../artifacts/phase1/autoware-bridge-20261101T233907283677Z/p104-review.json).
This review verifies capture completeness and explicitly reports baseline/scoring
readiness as false. Ruff and eight trace-integrity tests plus five existing audit
tests passed. Actual GPU/ROS tests provide the integration evidence.

## Timing interpretation and handoff

The supervisor's largest IMU observation gap was 0.6257 s. During that interval,
the bridge recorded six and the dedicated receiver seven IMU callbacks, locating
this extra gap in the supervisor's observation path rather than a stopped source.
This does not identify a specific native scheduling cause.

Within the dedicated receiver window, the largest upstream bridge callback gap
was 0.5447 s and the largest dedicated receive gap 0.5565 s at the same interval.
Median exact-match bridge-to-dedicated callback interval was 1.053 ms; maximum
118.227 ms. These are Linux callback intervals, not Windows publication-to-reception
latency, physical sensor age or a packet-loss estimate. They locate the remaining
larger gap upstream of the local relay; Windows publication versus TCP ingress versus
bridge scheduling is not distinguished by this instrumentation.

The unchanged scenario gap bound is 0.5 s. This capture **does not qualify fault
scoring or driving**. Startup signed IMU age reached 4.593 s; late-stage samples
were fresher, but endpoint freshness does not erase the transient. Raw image
drop-newest behavior and measured drops remain experimental platform conditions.

P1-05 must establish independent pose/orientation, velocity, collision and route
truth. Captured GNSS has a zero quaternion and cannot serve as complete ego pose.
P1-06 must initialize localization, resolve baseline timing/readiness limits and
verify route, engagement, driving and operator-stop outcomes. P1-07 must prove
relay pass-through and zero bypass before live faults. None is marked complete here.
