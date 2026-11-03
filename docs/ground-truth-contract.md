# Independent simulator evidence contract

**P1-05 DONE for the independent producer contract and bounded qualification.**
[P1-05 acceptance](p1-05-acceptance.md) is the authoritative contract and evidence
index. [Exporter implementation](truth-exporter.md) describes source, transport and
terminal commands. This supersedes the earlier GNSS candidate investigation.

| Signal | Verified producer/resolution |
| --- | --- |
| Pose | Direct rigidbody physics state plus scene MGRS origin; normalized ROS quaternion, map metres. Does not read GNSS/localization. |
| Frame | Root pose is awsim_ego_body. Runtime/source verified base_link offset is (0,0,0.04) m, identity relative rotation; rotate offset and correct point velocity. |
| Speed/turn | Body point velocity and angular velocity. Live displacement/integration and yaw/sign/scale checks passed. |
| Collision | Supported non-wheel body penetration queries plus latched impact callbacks; initial coverage explicit, unsupported/missing data unknown. Controlled overlap and clearance passed. |
| Generations | UUID/epoch/sequence ordering, fresh launches, large teleport detection, labelled backward-stamp branch and stale-generation rejection verified. Arbitrary small teleports are unsupported; restart player for run reset. |
| Goal | Independent map geometry, heading, stopped-point speed and continuous dwell. Boundary, leave/re-enter, gaps, generation, offset and motion tests passed; live stopped fixture passed. Freeze actual map goal in P1-06. |

The unused upstream odometry publisher is not a prerequisite: the versioned custom
truth stream supplies the verified contract. Early GNSS quaternions were invalid;
that faultable sensor stream remains unsuitable for full scoring pose.

A diagnostic fixture or short capture retains scoring_ready=false. P1-06 must verify
localization/TF conventions, actual map/route, sustained stream health and one manual
baseline before driving/fault scoring. IMU marker/configuration orientation differs
by 180 degrees; investigate measurement conventions before calibration changes.

```powershell
.\.venv\Scripts\python.exe setup.py --only truth-qualification
.\.venv\Scripts\python.exe setup.py --only truth-capture
```
