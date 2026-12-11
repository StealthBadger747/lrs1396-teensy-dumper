#!/usr/bin/env python3
"""Check recorded wiring against the sketch's GPIO allocation; never infer pins."""
import argparse
import csv
import hashlib
import json
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parent
FIELDS = ("tsop_pin", "fixture_contact", "signal", "board_evidence",
          "teensy_gpio_or_tie", "confidence")
TIES = {"TARGET_VCC", "GND", "OPEN"}


def digest(path):
    return hashlib.sha256(Path(path).read_bytes()).hexdigest()


def allocation(header=ROOT / "lrs1396_readonly/pinmap.h"):
    text = Path(header).read_text()
    text = re.sub(r"//[^\n]*|/\*.*?\*/", "", text, flags=re.S)
    arrays = []
    for name in ("kAddress", "kData"):
        match = re.search(rf"\b{name}\[\]\s*=\s*\{{([^}}]*)\}}", text)
        if not match:
            raise ValueError(f"cannot read {name} allocation")
        values = [v.strip() for v in match[1].split(",") if v.strip()]
        if not all(v.isdecimal() for v in values):
            raise ValueError("GPIO arrays must contain literal decimal pin numbers")
        arrays.append([int(v) for v in values])
    address, data = arrays
    if not 1 <= len(address) <= 23 or len(data) != 16:
        raise ValueError("allocation needs 1..23 address GPIOs and 16 data GPIOs")
    result = {f"A{i}": p for i, p in enumerate(address)}
    result.update({f"D{i}": p for i, p in enumerate(data)})
    for signal, name in (("CE#", "kCeN"), ("OE#", "kOeN")):
        match = re.search(rf"\b{name}\s*=\s*(\d+)\s*;", text)
        if not match:
            raise ValueError(f"cannot read {name} allocation")
        result[signal] = int(match[1])
    pins = list(result.values())
    if len(set(pins)) != len(pins) or any(p < 0 or p > 41 for p in pins):
        raise ValueError("duplicate or unavailable header GPIO in allocation")
    return result


def check(path=ROOT / "pinmap.csv", header=ROOT / "lrs1396_readonly/pinmap.h"):
    expected = allocation(header)
    with Path(path).open(newline="", encoding="utf-8-sig") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames != list(FIELDS):
            raise ValueError("pinmap.csv columns must be: " + ",".join(FIELDS))
        rows = list(reader)
    if len(rows) != 56:
        raise ValueError("record exactly 56 TSOP leads")
    seen_pins, seen_signals, contacts = set(), {}, {}
    errors = []
    for raw in rows:
        if None in raw or any(raw[k] is None for k in FIELDS):
            errors.append("malformed CSV row")
            continue
        row = {k: v.strip() for k, v in raw.items()}
        try:
            pin = int(row["tsop_pin"])
        except ValueError:
            errors.append("invalid TSOP lead number")
            continue
        if pin not in range(1, 57) or pin in seen_pins:
            errors.append(f"duplicate/out-of-range TSOP lead {pin}")
        seen_pins.add(pin)
        if (row["confidence"] != "VERIFIED" or not row["fixture_contact"] or
                not row["signal"] or not row["board_evidence"]):
            errors.append(f"lead {pin}: measurement, signal, fixture contact or verification missing")
            continue
        signal, connection = row["signal"], row["teensy_gpio_or_tie"]
        if signal in expected:
            if signal in seen_signals:
                errors.append(f"lead {pin}: duplicate signal {signal}")
            seen_signals[signal] = pin
            if connection != str(expected[signal]):
                errors.append(f"lead {pin}: {signal} must connect to Teensy GPIO {expected[signal]}")
        else:
            if connection not in TIES:
                errors.append(f"lead {pin}: fixed connection must be TARGET_VCC, GND or OPEN")
            required = {"WE#": "TARGET_VCC", "VCC": "TARGET_VCC",
                        "VSS": "GND", "GND": "GND", "NC": "OPEN"}.get(signal)
            if required and connection != required:
                errors.append(f"lead {pin}: {signal} requires {required}")
        previous = contacts.get(row["fixture_contact"])
        # Shared adapter supply pads are legitimate; bus nets must stay separate.
        if previous and not (connection in {"TARGET_VCC", "GND"} and previous == connection):
            errors.append(f"lead {pin}: fixture contact is shared by different nets")
        contacts[row["fixture_contact"]] = connection
    missing = sorted(set(expected) - set(seen_signals))
    if missing:
        errors.append("missing bus signals: " + ", ".join(missing))
    for signal in ("WE#", "VCC"):
        if not any(r.get("signal", "").strip() == signal for r in rows):
            errors.append(f"missing {signal} connection")
    if not any(r.get("signal", "").strip() in {"VSS", "GND"} for r in rows):
        errors.append("missing chip ground connection")
    if errors:
        raise ValueError("wiring is incomplete or inconsistent:\n" + "\n".join(errors))
    return {"schema": "lrs1396-recorded-wiring-v1", "csv_sha256": digest(path),
            "pinmap_id": "measured-" + digest(path)[:20],
            "gpio_allocation": expected, "leads": rows,
            "limit": "Checks recorded completeness/consistency, not electrical truth or voltage compatibility."}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("allocation", "check"))
    parser.add_argument("--csv", type=Path, default=ROOT / "pinmap.csv")
    args = parser.parse_args(argv)
    try:
        data = allocation() if args.command == "allocation" else check(args.csv)
        print(json.dumps(data, indent=2))
        return 0
    except (ValueError, OSError, csv.Error) as exc:
        print(f"error: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
