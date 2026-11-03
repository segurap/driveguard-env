#!/usr/bin/env bash
# Read-only inspection of the installed TensorRT helper source.
set -eu
docker exec driveguard-dev bash -c '
set -eu
find /home/dev/autoware/src -type d -name autoware_tensorrt_common -print | while read -r package; do
  printf "PACKAGE %s\n" "$package"
  find "$package/src" -maxdepth 2 -type f -name "*.cpp" -print
  grep -R -n -e createInferBuilder -e createBuilder -e loadEngine -e buildEngine -e setup -e engine_path "$package/src" "$package/include" | head -120
  for source in "$package/src/tensorrt_common.cpp" "$package/include/autoware/tensorrt_common/tensorrt_common.hpp"; do
    printf "\nSOURCE %s\n" "$source"
    cat "$source"
  done
done
printf "\nCLASSIFIER CALLERS\n"
root=/home/dev/autoware/src/universe/autoware_universe/perception
grep -R -n -e getInputDims -e getOutputDims -e getBuilderConfig -e getNetwork -e TrtCommon -e TrtConvCalib -e setup "$root/autoware_traffic_light_classifier/src" "$root/autoware_tensorrt_classifier" | head -140
cat "$root/autoware_tensorrt_common/include/autoware/tensorrt_common/tensorrt_conv_calib.hpp"
'
