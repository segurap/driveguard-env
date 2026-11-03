#!/usr/bin/env bash
set -eu
docker exec driveguard-dev bash -c '
root=/home/dev/autoware/src
printf "\nCLASSIFIER NODE\n"
for session in /tmp/driveguard-trt-qualification-*; do
  echo "QUALIFICATION $session"
  cat "$session/qualification.json" 2>/dev/null || true
  tail -35 "$session/car-0.log" 2>/dev/null || true
done
cat "$root/universe/autoware_universe/perception/autoware_traffic_light_classifier/src/traffic_light_classifier_node.cpp"
printf "\nDEFAULT ADAPI SOURCES\n"
find "$root" \( -path "*/autoware_default_adapi/src/*" -o -path "*/autoware_default_adapi_universe/src/*" \) -type f | while read -r file; do
  case "$file" in *localization*|*routing*|*operation_mode*) printf "\nSOURCE %s\n" "$file"; cat "$file";; esac
done
printf "\nADAPI STATUS/OPTIONS\n"
find "$root" -type f \( -name ResponseStatus.msg -o -name RouteOption.msg -o -name LocalizationInitializationState.msg -o -name OperationModeState.msg -o -name TrafficLightRoiArray.msg -o -name TrafficLightRoi.msg \) -print -exec cat {} \;
'
