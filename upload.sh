#!/usr/bin/env bash
set -euo pipefail

project_dir=$(cd -- "$(dirname -- "${BASH_SOURCE[0]}")" && pwd)
if [[ $# -lt 1 || $# -gt 2 || ( $# == 2 && $2 != --diagnostic && $2 != --acquire ) ]]; then
  echo 'Usage: upload.sh SERIAL_PORT [--diagnostic | --acquire]' >&2
  echo 'First upload: Teensy connected by USB only, fixture disconnected.' >&2
  exit 2
fi
mode=default
if [[ ${2:-} == --diagnostic ]]; then mode=empty-socket; fi
if [[ ${2:-} == --acquire ]]; then mode=acquire; fi
out="$project_dir/build/$mode"
if [[ ! -f "$out/lrs1396_readonly.ino.hex" ]]; then
  echo "Missing firmware in $out; run build.sh first." >&2
  exit 1
fi
python3 "$project_dir/build_artifact.py" verify "$mode"
cli=${ARDUINO_CLI:-arduino-cli}
config=()
if [[ -z ${ARDUINO_CLI:-} && -x "$project_dir/.toolchain/bin/arduino-cli" ]]; then
  cli="$project_dir/.toolchain/bin/arduino-cli"
  config=(--config-file "$project_dir/.toolchain/arduino-cli.yaml")
fi
if [[ -n ${ARDUINO_CONFIG_FILE:-} ]]; then config=(--config-file "$ARDUINO_CONFIG_FILE"); fi
exec "$cli" "${config[@]}" upload \
  --fqbn 'teensy:avr:teensy41:usb=serial,speed=600,opt=o2std,keys=en-us' \
  --port "$1" --input-file "$out/lrs1396_readonly.ino.hex"
