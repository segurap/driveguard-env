# Patches on the pinned Autoware

Small fixes and DriveGuard integrations for the commits in `autoware.lock.repos`. `scripts/install.sh source` applies each
`patches/<repo path>/*.patch` with `git apply` inside `~/autoware/src/<repo path>`, and `verify` checks they are in.
Keep each patch minimal, say why below, and drop it when a pin bump includes an upstream fix.

Found 2026-10-09 while running `shinjuku_spawn_to_lanelet249`: autonomous mode kept dropping (~450 times in a 5-minute
drive). Each drop triggers an MRM emergency stop; once the car is stopped at a light, that latches and it never pulls
away. Autoware's diagnostic graph makes autonomous available only when every input is exactly OK, so any WARN or
STALE causes a drop. With both patches the drops fell to ~9 per run (the rest are genuine NDT warnings).

## core/autoware_core/0001-ekf-empty-queue-diagnostics.patch

`ekf_localizer` reports `[WARN] twist/pose topic is delay; mahalanobis distance ... is large` on every 50 Hz cycle
that has no new twist/pose queued (delay=NaN, queue_size=0). Since autoware_core #680 (Apr 2026) the per-cycle
"gate passed" flags start at false and only become true when a measurement is processed. Twist comes at 30 Hz and
pose at 10 Hz, so ordinary jitter leaves empty cycles. Still present on upstream main (checked 2026-10-09).
Fix: start the flags at true, so only a measurement that actually fails a gate reports WARN. Cause of ~70% of drops.
Same core change as upstream PR autowarefoundation/autoware_core#1410 (open since 2026-08-30, changes requested
2026-09-10). Drop this patch once a pin bump includes #1410 or an equivalent fix.

## launcher/autoware_launch/0001-adapi-diag-timeouts.patch

`/adapi/node/{mrm_request,localization,routing}` publish their diagnostics at 1 Hz, but the main diagnostic graph
uses the default 1.0 s stale timeout, so any gap just over 1 s marks them STALE. Autoware's own
`autoware-carla.yaml` sets `timeout: 3.0` on these units; this patch does the same for the main graph (used by
AWSIM). Cause of ~30% of drops.

## launcher/autoware_launch/0002-driveguard-lidar-input.patch

Not a bug fix, DriveGuard's LiDAR fault injection needs it. Autoware's sensor kit has AWSIM's LiDAR topic
(`/sensing/lidar/top/pointcloud_raw_ex`) written into the launch file, so there was no way to put DriveGuard's relay
in between. With this patch Autoware reads the topic named in the `DRIVEGUARD_LIDAR_INPUT` environment variable
when it's set (the scenario runner sets it for LiDAR fault runs). When it isn't set, Autoware works exactly like
before. Keep it as long as DriveGuard injects LiDAR faults.

## launcher/autoware_launch/0003-driveguard-gnss-input.patch

Allows the pose initializer to read DriveGuard's GNSS relay via
`DRIVEGUARD_GNSS_INPUT`. The default remains
`/sensing/gnss/pose_with_covariance`. The GNSS delay and loss scenarios set
this variable for the Autoware launch.
