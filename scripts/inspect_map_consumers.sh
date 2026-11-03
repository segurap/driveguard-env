#!/usr/bin/env bash
# Read-only source inspection; no ROS launch, system logs, or parameter changes.
set -eu
docker exec driveguard-dev bash -c '
set -eu
root=/home/dev/autoware/src
for package in \
  "$root/core/autoware_core/map/autoware_map_height_fitter" \
  "$root/core/autoware_core/localization/autoware_pose_initializer" \
  "$root/universe/autoware_universe/perception/autoware_traffic_light_occlusion_predictor" \
  "$root/universe/autoware_universe/perception/autoware_compare_map_segmentation"; do
  printf "\nPACKAGE %s\n" "$package"
  grep -R -n -e map_loader_type -e pointcloud_map -e voxel_grid -e voxel_size "$package/src" "$package/include" "$package/config" 2>/dev/null | head -100 || true
done
cat "$root/core/autoware_core/map/autoware_map_height_fitter/src/map_height_fitter.cpp"
printf "\nMODEL CACHE FILES\n"
find /home/dev/autoware_data/ml_models/lidar_centerpoint /home/dev/autoware_data/ml_models/traffic_light_classifier -maxdepth 2 -type f -printf "%p %s bytes\n"
printf "\nTENSORRT CACHE HANDLING\n"
cat "$root/universe/autoware_universe/perception/autoware_traffic_light_classifier/launch/car_traffic_light_classifier.launch.xml"
cat "$root/universe/autoware_universe/perception/autoware_traffic_light_classifier/launch/pedestrian_traffic_light_classifier.launch.xml"
grep -R -n -e serialize -e engine_path -e engine_file -e saveEngine -e build_only "$root/universe/autoware_universe/common/autoware_tensorrt_common" "$root/universe/autoware_universe/perception/autoware_traffic_light_classifier" 2>/dev/null | head -90 || true
'
