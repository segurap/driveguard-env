# Patches on the pinned Autoware

Small fixes for Autoware bugs we hit at the commits in `autoware.lock.repos`. `scripts/install.sh source` applies each
`patches/<repo path>/*.patch` with `git apply` inside `~/autoware/src/<repo path>`, and `verify` checks they are in.
Keep each patch minimal, say why below, and drop it when a pin bump includes an upstream fix.

## universe/autoware_universe/0001-ring-outlier-row-step.patch

P1-04 loaded run `autoware-bridge-20261101T193246031247Z` repeatedly reported
`row_step=0` on filtered base_link clouds with 16-byte points. Container source review
found `RingOutlierFilterComponent::set_up_pointcloud_format` sets height, width,
endianness, density and fields but never sets row_step. Inspected source Git blob:
`bcea63c4b353b2d064eccc6dfb54820be8636a20`.

Set row_step to width * point_step for the unorganized height=1 output. This changes
only layout metadata, not point bytes, fields, timestamps, frame or filtering.
The existing source-install stage discovers this patch automatically. It is a prepared
source fix; the current image/container binaries do not include it until rebuilt.
Validate application, compile the affected package and inspect actual filtered clouds
before declaring the runtime warning resolved. Localization alignment and timing have
other possible causes; this patch does not establish their resolution.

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
