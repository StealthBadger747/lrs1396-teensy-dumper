#!/usr/bin/env python3
"""Capture LRS1396 flash using the dedicated Teensy 4.1 read-only firmware."""

import argparse
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import sys
import time
import uuid

from protocol import Client, ProtocolError


def utc_now():
    return datetime.now(timezone.utc).isoformat()


def number(value):
    try:
        return int(value, 0)
    except ValueError as exc:
        raise argparse.ArgumentTypeError("use an integer, optionally prefixed with 0x") from exc


def sha256_file(path):
    digest = hashlib.sha256()
    with open(path, "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            digest.update(block)
    return digest.hexdigest()


def content_state(path):
    all_ff, all_zero = True, True
    with open(path, "rb") as source:
        for block in iter(lambda: source.read(1024 * 1024), b""):
            all_ff = all_ff and not block.strip(b"\xff")
            all_zero = all_zero and not block.strip(b"\x00")
            if not all_ff and not all_zero:
                return "nonblank"
    return "all-ff" if all_ff else "all-zero"


def save_manifest(path, data):
    temporary = path.with_name(path.name + ".tmp-" + uuid.uuid4().hex)
    try:
        with temporary.open("x", encoding="utf-8") as out:
            json.dump(data, out, indent=2, sort_keys=True)
            out.write("\n")
            out.flush()
            os.fsync(out.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)


def validate_range(info, offset, length, chunk):
    if info["mode"] != "acquire" or info["pinmap_verified"] is not True:
        raise ValueError("firmware pin map is unverified; complete the wiring checks and rebuild for acquisition")
    if offset < 0 or length <= 0 or offset % 2 or length % 2:
        raise ValueError("offset and length must be even; length must be positive")
    if chunk < 2 or chunk % 2 or chunk > min(4096, info["max_read_bytes"]):
        raise ValueError("chunk size must be even and within the firmware's read limit")
    if offset + length > info["addressable_bytes"]:
        raise ValueError("requested range exceeds the configured address bus; this is not detected chip capacity")


def acquire(client, info, output, *, offset, length, chunk=4096, reverse=False,
            metadata=None, progress=None):
    """Preserve failed acquisitions and never replace an existing binary.

    The file contains the requested window starting at file offset zero, even
    when its chip offset is nonzero or chunks are read in descending order.
    """
    validate_range(info, offset, length, chunk)
    output = Path(output)
    part = Path(str(output) + ".part")
    manifest_path = Path(str(output) + ".json")
    for path in (output, part, manifest_path):
        if os.path.lexists(path):
            raise FileExistsError(f"refusing to overwrite {path}")
    # Reserve the manifest before opening the partial file. Both use exclusive
    # creation, including when another process races this acquisition.
    with manifest_path.open("x", encoding="utf-8"):
        pass
    manifest = {
        "schema": "lrs1396-acquisition-v1", "state": "incomplete",
        "started_utc": utc_now(), "requested_chip_offset": offset,
        "requested_length": length, "file_origin_chip_offset": offset,
        "read_order": "descending-chunks" if reverse else "ascending-chunks",
        "chunk_bytes": chunk, "completed_bytes": 0, "completed_chunks": 0,
        "firmware_info": info, "metadata": metadata or {},
        "physical_coverage": "unproven; configured address range is not detected capacity",
        "byte_order": info["serialization"], "events": list(client.events),
        "output": str(output), "partial_file": str(part),
    }
    owned_part = False
    try:
        save_manifest(manifest_path, manifest)
        with part.open("xb") as out:
            owned_part = True
            offsets = range(0, length, chunk)
            if reverse:
                offsets = reversed(offsets)
            for relative in offsets:
                count = min(chunk, length - relative)
                data = client.read(offset + relative, count)
                out.seek(relative)
                out.write(data)
                manifest["completed_bytes"] += count
                manifest["completed_chunks"] += 1
                if progress:
                    progress(manifest["completed_bytes"], length)
                # Preserve a checkpoint, including reverse-order sparse files.
                if manifest["completed_chunks"] % 64 == 0:
                    out.flush()
                    os.fsync(out.fileno())
                    manifest["events"] = list(client.events)
                    save_manifest(manifest_path, manifest)
            out.flush()
            os.fsync(out.fileno())
        if part.stat().st_size != length:
            raise ProtocolError("captured file has the wrong size")
        manifest["sha256"] = sha256_file(part)
        manifest["content_state"] = content_state(part)
        manifest["events"] = list(client.events)
        manifest["clean_transport"] = not client.events
        # link() fails atomically if the destination already exists; rename()
        # would silently replace it on Unix. Keep .part if linking is unsupported.
        os.link(part, output)
        part.unlink()
        manifest["state"] = "complete" if not client.events else "complete_with_transport_events"
        if manifest["content_state"] != "nonblank":
            manifest["state"] = "complete_blank_candidate"
        manifest["finished_utc"] = utc_now()
        save_manifest(manifest_path, manifest)
        return manifest
    except BaseException as exc:
        manifest["state"] = "incomplete"
        manifest["error"] = f"{type(exc).__name__}: {exc}"
        manifest["finished_utc"] = utc_now()
        manifest["events"] = list(client.events)
        if owned_part and part.exists():
            manifest["partial_file_size"] = part.stat().st_size
            manifest["partial_sha256"] = sha256_file(part)
        save_manifest(manifest_path, manifest)
        raise


def load_serial():
    try:
        import serial
        from serial.tools import list_ports
    except ImportError as exc:
        raise RuntimeError("pyserial is missing: install teensy_dumper/requirements.txt in a virtual environment") from exc
    return serial, list_ports


def open_transport(port, timeout):
    serial, list_ports = load_serial()
    if port == "auto":
        candidates = [p.device for p in list_ports.comports()
                      if p.vid == 0x16c0 and p.pid == 0x0483]
        if len(candidates) != 1:
            raise ValueError(f"found {len(candidates)} Teensy USB Serial ports; use ports, then specify --port")
        port = candidates[0]
    connection = serial.Serial(port, baudrate=115200, timeout=0.05, write_timeout=timeout)
    try:
        # The Teensy core reports Serial ready only 15 ms after DTR rises.
        # Allow the control transfer and ready interval before the first frame.
        connection.dtr = True
        time.sleep(0.05)
        connection.reset_input_buffer()
    except BaseException:
        connection.close()
        raise
    return connection


def parser():
    result = argparse.ArgumentParser(description=__doc__)
    result.add_argument("--port", default="auto", help="USB serial device (default: one auto-detected Teensy)")
    result.add_argument("--timeout", type=float, default=3.0, help="per-request timeout in seconds")
    result.add_argument("--retries", type=int, default=0,
                        help="transport retries; all events are logged and result remains flagged")
    commands = result.add_subparsers(dest="command", required=True)
    commands.add_parser("ports", help="list serial ports without opening them")
    commands.add_parser("info", help="inspect firmware mode, pin map, timing, and address limits")
    preview = commands.add_parser("preview", help="read a small window and print hex")
    preview.add_argument("--offset", type=number, default=0)
    preview.add_argument("--length", type=number, default=256)
    dump = commands.add_parser("dump", help="capture a window, preserving raw bytes and metadata")
    dump.add_argument("output", type=Path)
    dump.add_argument("--offset", type=number, default=0)
    dump.add_argument("--length", type=number, required=True, help="explicit window size; e.g. 0x400000")
    dump.add_argument("--chunk", type=number, default=4096)
    dump.add_argument("--reverse", action="store_true", help="read chunks in descending address order")
    dump.add_argument("--chip-label", default="LRS1396; top markings not recorded")
    dump.add_argument("--power-notes", default="not recorded")
    dump.add_argument("--notes", default="")
    pins = commands.add_parser("pins", help="empty-socket diagnostics (separate diagnostic build)")
    pins.add_argument("--socket-empty", action="store_true", required=True)
    pins.add_argument("--address", type=number, default=0, help="word-address value to hold")
    pins.add_argument("--ce", choices=("high", "low"), default="high")
    pins.add_argument("--oe", choices=("high", "low"), default="high")
    pins.add_argument("--hold", type=float, default=10, help="seconds; renews the firmware's short lease")
    commands.add_parser("idle", help="disable flash outputs and return address outputs to zero")
    return result


def main(argv=None):
    args = parser().parse_args(argv)
    if not 0 < args.timeout <= 60 or not 0 <= args.retries <= 10:
        print("error: timeout must be 0..60 seconds and retries 0..10", file=sys.stderr)
        return 2
    connection = None
    client = None
    try:
        if args.command == "ports":
            _, list_ports = load_serial()
            for port in list_ports.comports():
                print(f"{port.device}\t{port.description}\t{port.hwid}")
            return 0
        connection = open_transport(args.port, args.timeout)
        client = Client(connection, args.timeout, args.retries)
        info = client.info()
        if args.command == "info":
            print(json.dumps(info, indent=2, sort_keys=True))
        elif args.command == "preview":
            validate_range(info, args.offset, args.length, args.length)
            data = client.read(args.offset, args.length)
            for i in range(0, len(data), 16):
                print(f"{args.offset + i:08x}  {data[i:i + 16].hex(' ')}")
        elif args.command == "dump":
            metadata = {"port": connection.port, "chip_label": args.chip_label,
                        "fixture": "RT-TSOP56-A V1.1", "power_notes": args.power_notes,
                        "notes": args.notes, "source": "USB hardware acquisition"}
            last_progress = 0.0

            def progress(done, total):
                nonlocal last_progress
                now = time.monotonic()
                if done == total or now - last_progress >= 0.5:
                    print(f"\r{done:,}/{total:,} bytes ({done / total:.1%})", end="", file=sys.stderr, flush=True)
                    last_progress = now

            manifest = acquire(client, info, args.output, offset=args.offset,
                               length=args.length, chunk=args.chunk, reverse=args.reverse,
                               metadata=metadata, progress=progress)
            print(file=sys.stderr)
            print(f"Saved {args.output}\nSHA-256 {manifest['sha256']}\nManifest {args.output}.json")
            print("Coverage: requested window captured; physical chip capacity remains unproven.")
            if manifest["content_state"] != "nonblank":
                print(f"Capture is {manifest['content_state']}; preserved for diagnosis, not accepted as a firmware backup.", file=sys.stderr)
                return 1
        elif args.command == "pins":
            if info["mode"] != "empty-socket":
                raise ValueError("pins requires the separate empty-socket diagnostic firmware")
            if not 0 <= args.address < info["addressable_bytes"] // 2 or not 0 < args.hold <= 3600:
                raise ValueError("diagnostic address or hold duration is out of range")
            until = time.monotonic() + args.hold
            while time.monotonic() < until:
                value = client.pins(args.address, int(args.ce == "high"), int(args.oe == "high"))
                print(f"address=0x{args.address:x} CE#={args.ce} OE#={args.oe} D=0x{value:04x}", flush=True)
                time.sleep(min(0.4, max(0, until - time.monotonic())))
        elif args.command == "idle":
            client.idle()
        if client.events:
            print("Transport events (retain these with the capture):", file=sys.stderr)
            print(json.dumps(client.events, indent=2), file=sys.stderr)
            return 1
        return 0
    except KeyboardInterrupt:
        print("\nInterrupted; any capture remains incomplete in .part and .json files.", file=sys.stderr)
        return 130
    except (ProtocolError, ValueError, OSError, RuntimeError) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1
    finally:
        if connection is not None:
            # Flash is already deselected after every READ. A diagnostic lease
            # also expires autonomously if the USB link has failed.
            if client is not None and args.command == "pins":
                try:
                    client.idle()
                except (ProtocolError, OSError):
                    pass
            connection.close()


if __name__ == "__main__":
    sys.exit(main())
