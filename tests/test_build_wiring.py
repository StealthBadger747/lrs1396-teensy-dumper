"""Catch stale/wrong-mode uploads and incomplete or conflicting recorded wiring."""
import csv
import json
from pathlib import Path
import shutil
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
import build_artifact
import wiring


def simulated_rows():
    # Arbitrary test-only lead numbers, NEVER an actual LRS1396 pin assignment.
    nets = [(signal, str(gpio)) for signal, gpio in wiring.allocation().items()]
    nets += [("WE#", "TARGET_VCC"), ("VCC", "TARGET_VCC"), ("VSS", "GND")]
    nets += [("NC", "OPEN")] * (56 - len(nets))
    return [dict(zip(wiring.FIELDS, (str(i), f"SIMULATED-J1:{i}", signal,
                                    "SIMULATED TEST DATA; NOT PHYSICAL MEASUREMENTS",
                                    connection, "VERIFIED")))
            for i, (signal, connection) in enumerate(nets, 1)]


def write_rows(path, rows):
    with path.open("w", newline="") as f:
        writer = csv.DictWriter(f, wiring.FIELDS)
        writer.writeheader()
        writer.writerows(rows)


class WiringTests(unittest.TestCase):
    def test_current_verified_pinmap_passes_check(self):
        checked = wiring.check()
        self.assertEqual(len(checked["leads"]), 56)

    def test_incomplete_pinmap_cannot_enable_acquisition(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "incomplete.csv"
            rows = simulated_rows()
            rows[0]["confidence"] = "UNVERIFIED"
            write_rows(path, rows)
            with self.assertRaisesRegex(ValueError, "UNVERIFIED|incomplete"):
                wiring.check(path)

    def test_wiring_rejects_pin_conflicts_and_write_enable_low(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d) / "pins.csv"
            rows = simulated_rows()
            write_rows(path, rows)
            self.assertEqual(len(wiring.check(path)["leads"]), 56)
            for change in ("duplicate-pin", "shared-bus-contact", "we-low", "wrong-gpio", "unverified"):
                changed = [r.copy() for r in rows]
                if change == "duplicate-pin": changed[1]["tsop_pin"] = changed[0]["tsop_pin"]
                elif change == "shared-bus-contact": changed[1]["fixture_contact"] = changed[0]["fixture_contact"]
                elif change == "we-low": next(r for r in changed if r["signal"] == "WE#")["teensy_gpio_or_tie"] = "GND"
                elif change == "wrong-gpio": changed[0]["teensy_gpio_or_tie"] = "41"
                else: changed[0]["confidence"] = "UNVERIFIED"
                write_rows(path, changed)
                with self.subTest(change=change), self.assertRaises(ValueError):
                    wiring.check(path)


class ArtifactTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.root = Path(self.temp.name)
        shutil.copytree(ROOT / "lrs1396_readonly", self.root / "lrs1396_readonly")
        for name in ("build.sh", "upload.sh", "build_artifact.py", "wiring.py", "pinmap.csv"):
            shutil.copyfile(ROOT / name, self.root / name)
        self.patch = patch.object(build_artifact, "ROOT", self.root)
        self.patch.start()
        self.addCleanup(self.patch.stop)

    def build_record(self, mode="default"):
        out = self.root / "build" / mode
        build_artifact.prepare(mode, out)
        (out / "lrs1396_readonly.ino.hex").write_bytes(b"SIMULATED HEX; NOT UPLOADABLE")
        build_artifact.record_build(mode, out)
        return out

    def test_usb_only_mode_is_explicit_and_clears_stale_prepared_files(self):
        out = self.build_record()
        stale = out / "source/lrs1396_readonly/obsolete.h"
        stale.write_text("bad old header")
        build_artifact.prepare("default", out)
        self.assertFalse(stale.exists())
        sketch = (out / "source/lrs1396_readonly/lrs1396_readonly.ino").read_text()
        self.assertTrue(sketch.startswith("#define LRS_PINMAP_VERIFIED 0\n#define LRS_EMPTY_SOCKET_DIAGNOSTICS 0\n"))

    def test_upload_verification_rejects_changed_hex_source_and_wrong_mode(self):
        for change in ("hex", "source", "mode"):
            out = self.build_record()
            with self.subTest(change=change):
                if change == "hex": (out / "lrs1396_readonly.ino.hex").write_bytes(b"WRONG IMAGE")
                elif change == "source":
                    with (self.root / "lrs1396_readonly/pinmap.h").open("a") as f: f.write("\n// changed\n")
                with self.assertRaises(ValueError):
                    build_artifact.verify_build("empty-socket" if change == "mode" else "default", out)

    def test_acquisition_binds_to_complete_recorded_wiring(self):
        rows = simulated_rows()
        rows[0]["confidence"] = "UNVERIFIED"
        write_rows(self.root / "pinmap.csv", rows)
        with self.assertRaises(ValueError):
            self.build_record("acquire")
        rows = simulated_rows()
        write_rows(self.root / "pinmap.csv", rows)
        out = self.build_record("acquire")
        self.assertEqual(build_artifact.verify_build("acquire", out)["mode"], "acquire")
        rows[0]["board_evidence"] += "; EDITED"
        write_rows(self.root / "pinmap.csv", rows)
        with self.assertRaises(ValueError):
            build_artifact.verify_build("acquire", out)


if __name__ == "__main__":
    unittest.main()
