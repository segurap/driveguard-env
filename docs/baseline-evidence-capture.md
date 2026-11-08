# Passive baseline evidence producer

WBS 3.4.1: this adds the missing producer interface to the shared controller.
It does not qualify live driving, fault response, detection or autonomous fallback.

## Opt-in interface

`scripts/check_autoware_bridge.py --baseline-evidence` requires
`--route-completion` and its existing explicit route/build prerequisites.
It stages and hashes the core Python modules and result schema with the other
host inputs, then forwards `--capture-evidence` to `controlled_engagement.py`.
The controller accepts that flag only with `--goal-candidate`.
Existing calls without these flags retain their behavior.

No new route or vehicle command is added by capture. Do not run the moving stage
before the separate stationary, loss/recovery and guarded-stop gates pass.
This change does not repair or requalify the legacy controller's STOP proof.

## Captured semantics

- Arm only after readiness holds and AUTONOMOUS mode is observed.
- Exclude cached readiness callbacks. The first fresh simulation-clock callback
  after arming establishes the absolute origin; pre-origin truth is excluded.
- Keep only callback-delivered, qualified independent truth in that run's session
  and epoch. Validate ordering, gaps, collision coverage and geometry through the
  existing `TruthMonitor`. Record run-relative simulation timestamps.
- Allow up to 0.5 seconds for initial clock/truth arrival; require fresh and
  advancing clock and truth thereafter. Missing, stale, regressing, reordered,
  unqualified or mismatched evidence retains explicit issues and scores invalid.
- Mark route completion only when the existing independent goal tracker confirms
  it. Route completion is not inferred from a requested destination.
- Freeze the scoring window before normal cleanup. The routine post-goal STOP
  is not an in-run operator intervention. On failure/interruption before the goal,
  retain aborted state, the last available in-run clock at safety STOP request,
  and service response success separately from physical stopped proof.
- Write `baseline-evidence.json` using the existing CLI evidence shape and
  `clock_origin_s` / `baseline_capture_issues` in `route-completion.json`.
  A never-started capture has no invented origin or collision state.

The host exports evidence on successful and failed attempts. Missing or incomplete
requested capture fails explicitly. The evidence reader, evaluator and result
writer still determine scored outcome; a host process exit is not an evaluation.
Evidence-file writes surface I/O errors; only the result writer provides atomic
result persistence.

## Verification and limits

Offline tests exercise real producer export, evidence parsing, evaluation and
result save/load for passed, failed, invalid and aborted cases. Deployment tests
copy the exact host input set and import it outside the checkout, and reject a
capture flag outside its route stage before runtime work.

```text
python -m pytest src/driveguard_core/test/test_capture.py -q
python -m unittest discover -s scripts -p test_baseline_capture_deployment.py
```

Use the installed environment documented in [offline-core](offline-core.md).
No ROS/GPU/simulator test is implied. The optional packaged `run-baseline` adapter
still expects a separately supplied extended host harness (including output/cancel
and profile options); this capture change alone does not make that adapter a
standalone shared deployment.

Detection timestamps, autonomous fallback commands, actual fault intervals and
downstream effects remain unimplemented here. Do not manufacture them from STOP
requests or requested fault schedules. See [WBS 3.4](https://github.com/segurap/driveguard-env/issues/17).
