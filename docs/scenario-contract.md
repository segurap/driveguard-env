# Scenario contract version 1

`driveguard_core.scenario.load_scenario` validates YAML without launching ROS or AWSIM.
Every scenario must declare integer `schema_version: 1`. Missing versions and other
versions are rejected; migrate older YAML explicitly rather than silently defaulting.

## Delivery and acceptance

This document accompanies the offline contract delivery candidate for
[WBS 2.2](https://github.com/segurap/driveguard-env/issues/11).
Offline validation does not establish live application or team acceptance.
See [offline installation and usage](offline-core.md) and the
[result contract](result-contract.md).

Required execution metadata:

| Field | Contract |
| --- | --- |
| `seed` | Integer in [0, 4294967295], including zero; booleans are rejected. A future runner must apply and record it for each stochastic subsystem. Parsing alone does not guarantee deterministic simulation. |
| `clock_domain` | `simulation`; schedule and timeout durations use simulation seconds, never wall time. Wall time may separately supervise process health. |
| `run_start` | `autonomous_ready`; t=0 is the first fresh simulation-clock sample after localization, route and evidence readiness hold and autonomous mode is confirmed. Startup time is excluded. A runner must retain the absolute clock origin and abort on clock regression or epoch change. |
| `autoware_configuration` | Human-readable configuration label. |
| `configuration_identity` | `sha256:` followed by 64 lowercase hexadecimal digits: digest of the exact effective configuration artifact. For multiple inputs, hash a retained manifest containing the hashes of all configuration inputs and effective parameters. The runner must verify the digest before engagement; the parser only validates its syntax. |

Omitted `fault` and `fault: null` both mean baseline: no injection is requested.
Baseline success requires the evaluator's normal evidence and route criteria; fault
response limits are inactive. A fault run schedules activation relative to t=0,
with its active interval [activation_time_s, activation_time_s + duration_s).
The interval must end at or before timeout_s. Requested timing is not evidence of
actual activation; live scheduling and actual timing recording remain future work.

The bundled Shinjuku scenario remains illustrative, not the qualified live route.
Its configuration digest identifies the comfortable-stop-enabled profile used
when the offline fixture was prepared, not a complete installed Autoware
configuration. This contribution does not deliver that runtime profile. Replace
both its label and digest with verified effective configuration provenance for
live use. Map/build identities belong in run provenance.

From the repository root, run:

```text
python -m pytest src/driveguard_core/test/test_scenario.py -v
python -m pytest -q
```

The tests use offline fixtures; a supported simulator host and producer review
are separate acceptance gates.
