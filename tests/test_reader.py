"""Exercise real firmware via a GPIO/USB simulator, plus acquisition failures.

Run: python3 -m unittest discover -s teensy_dumper/tests -v
Requires g++ for the actual .ino integration tests; no Teensy is required.
"""

import hashlib
import io
import json
import os
from pathlib import Path
import select
import struct
import subprocess
import sys
import tempfile
import time
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from capture import acquire, main
from protocol import Client, DeviceError, ProtocolError, HEADER, INFO, READ, U32, encode_frame


def expected_bytes(offset, length):
    result = bytearray()
    for address in range(offset // 2, (offset + length) // 2):
        value = ((address * 40503) ^ (address >> 7) ^ 0x5aa5) & 0xffff
        result.extend(struct.pack(">H", value))
    return bytes(result)


class Simulator:
    def __init__(self, binary):
        self.process = subprocess.Popen([str(binary)], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE)
        self.port = "SIMULATED-TEENSY"

    def write(self, data):
        # Deliberately fragmented request delivery, including partial writes.
        count = self.process.stdin.write(data[:7])
        self.process.stdin.flush()
        return count

    def read(self, count):
        if select.select([self.process.stdout], [], [], 0.01)[0]:
            return os.read(self.process.stdout.fileno(), min(count, 11))
        return b""

    def reset_input_buffer(self):
        while select.select([self.process.stdout], [], [], 0)[0]:
            if not os.read(self.process.stdout.fileno(), 8192):
                break

    def close(self):
        if self.process.stdin.closed:
            return
        self.process.stdin.close()
        self.process.wait(timeout=3)
        error = self.process.stderr.read().decode()
        self.process.stdout.close()
        self.process.stderr.close()
        if self.process.returncode:
            raise AssertionError(f"firmware invariant failed: {error}")


class FirmwareTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.temp = tempfile.TemporaryDirectory()
        cls.binaries = {}
        for mode in ("unconfigured", "acquire", "empty-socket", "unstable", "usb-warmup"):
            binary = Path(cls.temp.name) / mode
            flags = []
            if mode in ("acquire", "unstable"):
                flags += ["-DLRS_PINMAP_VERIFIED=1", '-DLRS_PINMAP_ID="SIMULATED-PINMAP"']
            if mode == "empty-socket":
                flags += ["-DLRS_EMPTY_SOCKET_DIAGNOSTICS=1"]
            if mode == "unstable":
                flags += ["-DSIM_UNSTABLE"]
            if mode == "usb-warmup":
                flags += ["-DSIM_USB_WARMUP"]
            subprocess.run(["g++", "-std=c++17", "-O2", "-Wall", "-Wextra", "-Werror",
                            "-DARDUINO_TEENSY41", "-DUSB_SERIAL", *flags,
                            "-I", str(ROOT / "tests"), str(ROOT / "tests/firmware_sim.cpp"),
                            "-o", str(binary)], check=True, capture_output=True, text=True)
            cls.binaries[mode] = binary

    @classmethod
    def tearDownClass(cls):
        cls.temp.cleanup()

    def client(self, mode="acquire"):
        serial = Simulator(self.binaries[mode])
        self.addCleanup(serial.close)
        return Client(serial, timeout=2)

    def test_default_info_works_and_reads_are_inhibited(self):
        client = self.client("unconfigured")
        info = client.info()
        self.assertEqual(info["mode"], "unconfigured")
        self.assertFalse(info["pinmap_verified"])
        self.assertEqual(info["address_gpios"], [33, 31, 30, 29, 28, 27, 26, 25, 8, 7, 6, 5, 4, 3, 2, 1, 0, 24, 11, 10, 9])
        with self.assertRaises(DeviceError) as error:
            client.read(0, 256)
        self.assertEqual(error.exception.status, 3)
        client.idle()

    def test_first_request_is_queued_during_usb_ready_interval(self):
        client = self.client("usb-warmup")
        self.assertEqual(client.info()["mode"], "unconfigured")

    def test_real_firmware_data_order_and_high_address_bits(self):
        client = self.client()
        self.assertEqual(client.info()["mode"], "acquire")
        for offset in (0, 0xfe, 0x10000, 0x200000, 0x3ff000):
            with self.subTest(offset=offset):
                self.assertEqual(client.read(offset, 4096), expected_bytes(offset, 4096))

    def test_reject_overflow_and_odd_ranges_without_losing_sync(self):
        client = self.client()
        for offset, count in ((1, 2), (0, 3), (0, 0), (0x3ffffe, 4), (0xfffffffe, 2), (0, 4098)):
            with self.subTest(offset=offset, count=count):
                with self.assertRaises(DeviceError) as error:
                    client.exchange(READ, offset, U32.pack(count))
                self.assertEqual(error.exception.status, 4)
        self.assertEqual(client.read(0, 2), expected_bytes(0, 2))

    def test_corrupt_request_is_rejected_and_next_request_succeeds(self):
        client = self.client()
        bad = bytearray(encode_frame(READ, 100, 0, U32.pack(2)))
        bad[-1] ^= 1
        left = bytes(bad)
        while left:
            left = left[client.transport.write(left):]
        frame = client._read_frame(time.monotonic() + 2)
        self.assertEqual(frame.status, 2)
        self.assertEqual(client.read(0, 2), expected_bytes(0, 2))

    def test_zero_request_id_is_rejected(self):
        client = self.client()
        data = encode_frame(INFO, 0)
        while data:
            data = data[client.transport.write(data):]
        frame = client._read_frame(time.monotonic() + 2)
        self.assertEqual(frame.status, 1)
        self.assertEqual(client.info()["mode"], "acquire")

    def test_noise_partial_and_oversize_requests_resynchronize(self):
        client = self.client()
        header = HEADER.pack(b"LRS1", 1, INFO, 0, 99, 0, 0xffffffff)
        data = b"noiseLL" + header
        while data:
            data = data[client.transport.write(data):]
        frame = client._read_frame(time.monotonic() + 2)
        self.assertEqual(frame.status, 1)
        client.transport.write(b"LRS1\x01")
        time.sleep(1.1)
        self.assertEqual(client.info()["mode"], "acquire")

    def test_unstable_chip_data_aborts_without_retry(self):
        client = self.client("unstable")
        client.retries = 2
        with self.assertRaisesRegex(DeviceError, "offset 0x100"):
            client.read(0x100, 16)
        self.assertEqual(len(client.events), 1)
        self.assertEqual(client.events[0]["status"], 6)

    def test_diagnostics_are_separate_from_acquisition(self):
        client = self.client("empty-socket")
        self.assertEqual(client.info()["mode"], "empty-socket")
        self.assertEqual(client.pins(0x100, 1, 1), 0xa55a)
        client.idle()
        with self.assertRaises(DeviceError):
            client.read(0, 2)
        acquire_client = self.client()
        with self.assertRaises(DeviceError) as error:
            acquire_client.pins(0)
        self.assertEqual(error.exception.status, 7)

    def test_diagnostic_lease_expires_without_host_traffic(self):
        client = self.client("empty-socket")
        client.pins(0, 0, 0)
        time.sleep(1.7)
        # Simulator continuously asserts CE#/OE# inactive after lease expiry.
        self.assertEqual(client.info()["mode"], "empty-socket")

    def test_forward_reverse_captures_preserve_nonzero_origin(self):
        client = self.client()
        info = client.info()
        with tempfile.TemporaryDirectory() as directory:
            images = []
            for reverse in (False, True):
                output = Path(directory) / f"{reverse}.bin"
                manifest = acquire(client, info, output, offset=0x10000,
                                   length=10000, reverse=reverse)
                self.assertEqual(output.read_bytes(), expected_bytes(0x10000, 10000))
                self.assertFalse(Path(str(output) + ".part").exists())
                self.assertEqual(manifest["state"], "complete")
                self.assertEqual(manifest["file_origin_chip_offset"], 0x10000)
                self.assertEqual(manifest["sha256"], hashlib.sha256(output.read_bytes()).hexdigest())
                images.append(output.read_bytes())
            self.assertEqual(*images)

    def test_full_4mib_transfer_matches_the_expected_image(self):
        client = self.client()
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "four-mib.bin"
            manifest = acquire(client, client.info(), output, offset=0, length=0x400000)
            self.assertEqual(output.stat().st_size, 0x400000)
            self.assertEqual(manifest["sha256"], hashlib.sha256(expected_bytes(0, 0x400000)).hexdigest())

    def test_capture_cli_with_same_firmware(self):
        transport = Simulator(self.binaries["acquire"])
        self.addCleanup(transport.close)
        with tempfile.TemporaryDirectory() as directory:
            output = Path(directory) / "cli.bin"
            with patch("capture.open_transport", return_value=transport), \
                 patch("sys.stdout", new_callable=io.StringIO), \
                 patch("sys.stderr", new_callable=io.StringIO):
                code = main(["dump", str(output), "--length", "0x2000", "--reverse"])
            self.assertEqual(code, 0)
            self.assertEqual(output.read_bytes(), expected_bytes(0, 8192))


class ReplyTransport:
    def __init__(self, transform=lambda value: value):
        self.buffer = bytearray()
        self.transform = transform
        self.calls = 0

    def write(self, data):
        _, _, cmd, _, request_id, offset, length = HEADER.unpack(data[:20])
        self.calls += 1
        count = U32.unpack(data[20:24])[0] if cmd == READ else 0
        response = encode_frame(cmd, request_id, offset, expected_bytes(offset, count))
        self.buffer.extend(self.transform(response))
        return len(data)

    def read(self, count):
        result = self.buffer[:count]
        del self.buffer[:count]
        return bytes(result)

    def reset_input_buffer(self):
        self.buffer.clear()


class FailureTests(unittest.TestCase):
    def test_info_rejects_inconsistent_modes_and_geometry(self):
        base = {"mode": "acquire", "pinmap_verified": True, "max_read_bytes": 4096,
                "addressable_bytes": 0x400000, "serialization": "word-msb-first"}
        for change in ({"pinmap_verified": 1}, {"pinmap_verified": False},
                       {"mode": "unknown"}, {"addressable_bytes": 0x400002},
                       {"addressable_bytes": 1 << 25}, {"max_read_bytes": 3}):
            info = base | change
            transport = ReplyTransport(lambda f: encode_frame(
                f[5], U32.unpack(f[8:12])[0], 0, json.dumps(info).encode()))
            with self.subTest(change=change), self.assertRaises(ProtocolError):
                Client(transport).info()

    def test_blank_capture_is_preserved_but_flagged(self):
        client = Client(ReplyTransport(lambda f: encode_frame(
            f[5], U32.unpack(f[8:12])[0], U32.unpack(f[12:16])[0], b"\xff" * len(f[20:-4]))))
        info = {"mode": "acquire", "pinmap_verified": True, "max_read_bytes": 4096,
                "addressable_bytes": 0x400000, "serialization": "word-msb-first"}
        with tempfile.TemporaryDirectory() as directory:
            path = Path(directory) / "blank.bin"
            manifest = acquire(client, info, path, offset=0, length=16)
            self.assertEqual(path.read_bytes(), b"\xff" * 16)
            self.assertEqual(manifest["state"], "complete_blank_candidate")
            self.assertEqual(manifest["content_state"], "all-ff")

    def test_crc_corruption_truncation_and_wrong_header_are_rejected(self):
        def wrong_id(frame):
            return encode_frame(frame[5], 999, 0, frame[20:-4])

        def wrong_offset(frame):
            return encode_frame(frame[5], U32.unpack(frame[8:12])[0], 2, frame[20:-4])

        cases = [lambda f: f[:-1] + bytes([f[-1] ^ 1]), lambda f: f[:-3], wrong_id, wrong_offset,
                 lambda f: encode_frame(f[5], U32.unpack(f[8:12])[0], 0, f[20:-6])]
        for transform in cases:
            client = Client(ReplyTransport(transform), timeout=0.01)
            with self.subTest(transform=transform):
                with self.assertRaises(ProtocolError):
                    client.read(0, 16)

    def test_transport_retry_is_logged_and_not_reported_as_clean(self):
        attempts = 0

        def corrupt_once(frame):
            nonlocal attempts
            attempts += 1
            return frame[:-1] + bytes([frame[-1] ^ 1]) if attempts == 1 else frame

        client = Client(ReplyTransport(corrupt_once), timeout=0.01, retries=1)
        info = {"mode": "acquire", "pinmap_verified": True, "max_read_bytes": 4096,
                "addressable_bytes": 0x400000, "serialization": "word-msb-first"}
        with tempfile.TemporaryDirectory() as directory, patch("protocol.time.sleep"):
            manifest = acquire(client, info, Path(directory) / "retry.bin", offset=0, length=16)
        self.assertEqual(manifest["state"], "complete_with_transport_events")
        self.assertFalse(manifest["clean_transport"])
        self.assertEqual(len(manifest["events"]), 1)

    def test_failed_and_interrupted_capture_remain_partial(self):
        info = {"mode": "acquire", "pinmap_verified": True, "max_read_bytes": 4096,
                "addressable_bytes": 0x400000, "serialization": "word-msb-first"}
        for reverse in (False, True):
            for exception in (ProtocolError("link lost"), KeyboardInterrupt()):
                client = Client(ReplyTransport())
                real_read = client.read
                calls = 0

                def read(offset, length):
                    nonlocal calls
                    calls += 1
                    if calls == 2:
                        raise exception
                    return real_read(offset, length)

                client.read = read
                with self.subTest(reverse=reverse, exception=type(exception)), tempfile.TemporaryDirectory() as directory:
                    path = Path(directory) / "failed.bin"
                    with self.assertRaises(type(exception)):
                        acquire(client, info, path, offset=0, length=8192, reverse=reverse)
                    self.assertFalse(path.exists())
                    self.assertTrue(Path(str(path) + ".part").exists())
                    manifest = json.loads(Path(str(path) + ".json").read_text())
                    self.assertEqual(manifest["state"], "incomplete")
                    self.assertEqual(manifest["completed_bytes"], 4096)
                    self.assertEqual(manifest["completed_chunks"], 1)

    def test_no_existing_capture_or_metadata_is_overwritten(self):
        info = {"mode": "acquire", "pinmap_verified": True, "max_read_bytes": 4096,
                "addressable_bytes": 0x400000, "serialization": "word-msb-first"}
        for suffix in ("", ".part", ".json"):
            with self.subTest(suffix=suffix), tempfile.TemporaryDirectory() as directory:
                path = Path(directory) / "original.bin"
                existing = Path(str(path) + suffix)
                existing.write_bytes(b"precious")
                with self.assertRaises(FileExistsError):
                    acquire(Client(ReplyTransport()), info, path, offset=0, length=16)
                self.assertEqual(existing.read_bytes(), b"precious")


if __name__ == "__main__":
    unittest.main()
