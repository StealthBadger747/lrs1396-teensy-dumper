#!/usr/bin/env python3
"""Prepare explicit build modes and bind upload artifacts to their inputs."""
import argparse
import json
from pathlib import Path
import shutil
import sys

from wiring import check as check_wiring, digest

ROOT = Path(__file__).resolve().parent
FQBN = "teensy:avr:teensy41:usb=serial,speed=600,opt=o2std,keys=en-us"
MODES = ("default", "empty-socket", "acquire")


def source_inputs():
    paths = sorted((ROOT / "lrs1396_readonly").glob("*"))
    paths += [ROOT / n for n in ("build.sh", "upload.sh", "build_artifact.py", "wiring.py")]
    return {str(p.relative_to(ROOT)): digest(p) for p in paths if p.is_file()}


def prepare(mode, output):
    (output / "build.json").unlink(missing_ok=True)
    inputs = source_inputs()
    measured = check_wiring(ROOT / "pinmap.csv", ROOT / "lrs1396_readonly/pinmap.h") if mode == "acquire" else None
    source = output / "source/lrs1396_readonly"
    if source.exists():
        shutil.rmtree(source)
    source.mkdir(parents=True, exist_ok=True)
    for path in (ROOT / "lrs1396_readonly").glob("*.h"):
        (source / path.name).write_bytes(path.read_bytes())
    prefix = (f"#define LRS_PINMAP_VERIFIED {int(mode == 'acquire')}\n"
              f"#define LRS_EMPTY_SOCKET_DIAGNOSTICS {int(mode == 'empty-socket')}\n")
    if measured:
        prefix += f'#define LRS_PINMAP_ID "{measured["pinmap_id"]}"\n'
    (source / "lrs1396_readonly.ino").write_text(
        prefix + (ROOT / "lrs1396_readonly/lrs1396_readonly.ino").read_text())
    if inputs != source_inputs():
        raise ValueError("source changed while preparing the sketch; rebuild")
    record = {"schema": "lrs1396-build-v1", "mode": mode, "fqbn": FQBN,
              "source_sha256": inputs, "wiring": measured,
              "prepared_source_sha256": {p.name: digest(p) for p in source.iterdir() if p.is_file()}}
    (output / "prepared.json").write_text(json.dumps(record, indent=2) + "\n")


def verify_inputs(record, mode):
    if record.get("mode") != mode or record.get("fqbn") != FQBN:
        raise ValueError("build mode/target does not match upload request")
    if record.get("source_sha256") != source_inputs():
        raise ValueError("source changed since compilation; rebuild before uploading")
    if mode == "acquire" and record.get("wiring") != check_wiring(
            ROOT / "pinmap.csv", ROOT / "lrs1396_readonly/pinmap.h"):
        raise ValueError("recorded wiring changed since compilation; rebuild")


def record_build(mode, output):
    record = json.loads((output / "prepared.json").read_text())
    verify_inputs(record, mode)
    source = output / "source/lrs1396_readonly"
    actual = {p.name: digest(p) for p in source.iterdir() if p.is_file()}
    if actual != record["prepared_source_sha256"]:
        raise ValueError("prepared sketch changed during compilation")
    record["hex_sha256"] = digest(output / "lrs1396_readonly.ino.hex")
    (output / "build.json").write_text(json.dumps(record, indent=2) + "\n")


def verify_build(mode, output):
    record = json.loads((output / "build.json").read_text())
    verify_inputs(record, mode)
    if digest(output / "lrs1396_readonly.ino.hex") != record.get("hex_sha256"):
        raise ValueError("HEX checksum does not match its build record; rebuild")
    return record


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "record", "verify"))
    parser.add_argument("mode", choices=MODES)
    args = parser.parse_args(argv)
    output = ROOT / "build" / args.mode
    try:
        if args.command == "prepare":
            # A failed/rejected rebuild must never leave an old HEX uploadable.
            prepare(args.mode, output)
        elif args.command == "record":
            record_build(args.mode, output)
        else:
            verify_build(args.mode, output)
        return 0
    except (ValueError, OSError, KeyError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
