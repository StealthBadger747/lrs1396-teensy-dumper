#!/usr/bin/env bash
set -euo pipefail

project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
mode=default
if [[ ${1:-} == --diagnostic && $# == 1 ]]; then
  mode=empty-socket
elif [[ ${1:-} == --acquire && $# == 1 ]]; then
  mode=acquire
elif [[ $# != 0 ]]; then
  echo 'Usage: build.sh [--diagnostic | --acquire]' >&2
  echo 'Default is always USB-only; acquisition requires a complete recorded pinmap.csv.' >&2
  exit 2
fi

cli=${ARDUINO_CLI:-arduino-cli}
config=()
if [[ -z ${ARDUINO_CLI:-} && -x "$project_dir/.toolchain/bin/arduino-cli" ]]; then
  cli="$project_dir/.toolchain/bin/arduino-cli"
  config=(--config-file "$project_dir/.toolchain/arduino-cli.yaml")
fi
if [[ -n ${ARDUINO_CONFIG_FILE:-} ]]; then
  config=(--config-file "$ARDUINO_CONFIG_FILE")
fi

out="$project_dir/build/$mode"
source_dir="$out/source/lrs1396_readonly"
python3 "$project_dir/build_artifact.py" prepare "$mode"
"$cli" "${config[@]}" compile \
  --fqbn 'teensy:avr:teensy41:usb=serial,speed=600,opt=o2std,keys=en-us' \
  --warnings all --output-dir "$out" "$source_dir"
"$cli" "${config[@]}" version > "$out/toolchain.txt"
"$cli" "${config[@]}" core list >> "$out/toolchain.txt"
cp "$project_dir/lrs1396_readonly/pinmap.h" "$out/pinmap.h"
printf 'Build mode: %s\n' "$mode" >> "$out/toolchain.txt"
sha256sum "$out/lrs1396_readonly.ino.hex" > "$out/SHA256SUMS"
python3 "$project_dir/build_artifact.py" record "$mode"
printf 'Firmware: %s/lrs1396_readonly.ino.hex\n' "$out"
