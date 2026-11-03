# Selected Autoware configurations

Selected on 2026-10-24 under the user's instruction to pick two configurations.

| ID | File | Intended difference |
| --- | --- | --- |
| `comfortable_stop_enabled` | `comfortable_stop_enabled.param.yaml` | `use_comfortable_stop: true` (pinned reference default) |
| `comfortable_stop_disabled` | `comfortable_stop_disabled.param.yaml` | `use_comfortable_stop: false` |

All other parameters, software pins and DriveGuard patches remain identical. These files
configure the MRM handler only; they are not complete vehicle configurations or launch files.
Load them only for the MRM handler despite the standard wildcard root.

The experiment asks whether allowing comfortable stop changes response time, stopping
distance and selected MRM behavior under equivalent sensor faults. We do not assume every
fault triggers MRM, that GNSS is required by this localization setup, or that toggling this
setting guarantees a different verdict. Record no difference if that is what runs show.
Keep initial route, speed conditions, seed, fault schedule and scoring criteria identical.
MRM state is supplemental; score primary metrics from simulator observations.

## Pinned source verification

The parameters are copied from the locked launch repository's
[MRM handler parameter file](https://github.com/autowarefoundation/autoware_launch/blob/f942598d44b5769353167c76b784323d5c14c8c7/autoware_launch/config/system/mrm_handler/mrm_handler.param.yaml).
Only B's `use_comfortable_stop` differs. The locked universe repository documents
[MRM behavior selection and interfaces](https://github.com/autowarefoundation/autoware_universe/blob/02a589200c1af644ca4b4cb3ed98695b4b62118b/system/autoware_mrm_handler/README.md).

The pinned universe parameter schema also requires `turning_indicator_on.emergency`,
which is absent from the pinned launch default. These profiles preserve the launch default;
they are not claimed to pass that upstream schema. Resolve the discrepancy against the
actual node declarations at integration, applying any necessary correction equally to both.

Initial SHA-256 values (recalculate after any edit):

- Enabled: `bf81a29c1d1b0ff17820bcd235aafaa66c65fa18ea6a333d6c4120a7adbe76a7`
- Disabled: `91c2676699b9653297e6a561864a50fad7c95747be2b5788162ea88c73b2ffef`

## Integration gate

The pinned
[system component launch](https://github.com/autowarefoundation/autoware_launch/blob/f942598d44b5769353167c76b784323d5c14c8c7/autoware_launch/launch/components/tier4_system_component.launch.xml)
sets `mrm_handler_param_path` explicitly to its package's default file. Consequently,
passing a guessed top-level CLI argument is not a verified way to apply these profiles.
Phase 3 must supply this file through a DriveGuard-owned launch/configuration overlay,
without editing the upstream checkout. Verify the complete include chain before wiring it.

Before comparison, discover the actual MRM handler node, dump effective parameters,
and verify this flag and all remaining values against the selected file. Record the dump,
file SHA-256 and launch configuration hash with the run. Runtime activation is pending;
file existence is not evidence that Autoware loaded the profile.
