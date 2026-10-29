# Initial and goal poses for the headless navigation test

These poses were recorded when the Shinjuku AWSIM/Autoware run accepted a route on
2026-10-22 at 07:01:14 UTC. Both poses use Autoware's `map` coordinate frame and
the map at `/home/dev/autoware_map/Shinjuku-Map/map` on the tested Pod. Position
values are in meters; orientations are quaternions in `(x, y, z, w)` order.

| Pose | Position `(x, y, z)` | Orientation `(x, y, z, w)` |
| --- | --- | --- |
| Initial vehicle pose | `(81377.355559, 49916.901083, 41.273639)` | `(0.000500, -0.005030, 0.290327, 0.956914)` |
| Goal pose | `(81401.156250, 49957.417969, 0.000000)` | `(0.000000, 0.000000, 0.766374, 0.642395)` |

The goal heading is approximately **1.74635 rad (100.06°)** in the map frame.
The goal's `z=0` is the value RViz submitted and the mission planner accepted;
it is deliberately retained here even though the initial vehicle pose had a
nonzero elevation.

For a headless test, the goal fields for Autoware's
`/api/routing/set_route_points` service are:

```yaml
header:
  frame_id: map
goal:
  position: {x: 81401.156250, y: 49957.417969, z: 0.0}
  orientation: {x: 0.0, y: 0.0, z: 0.766374, w: 0.642395}
waypoints: []
```

The initial pose is a snapshot logged by the mission planner when it accepted
the route, not a requirement to overwrite localization. For a comparable
headless run, use the same map and start AWSIM near that pose before setting
the goal. The planner generated a 31-segment route in the recorded run.

Source: `/workspace/driveguard-diagnostics/run-20261022T065531Z/Autoware.stdout.log`
on the tested Runpod Pod. The log records the RViz goal and the mission
planner's accepted initial and goal poses at 07:01:13–07:01:14 UTC.
