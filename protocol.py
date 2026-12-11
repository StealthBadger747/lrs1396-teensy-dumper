"""LRS1 wire protocol shared by the capture CLI and hardware-free tests."""

from dataclasses import dataclass
import json
import struct
import time
import zlib

MAGIC = b"LRS1"
VERSION = 1
HEADER = struct.Struct("<4sBBHIII")
U32 = struct.Struct("<I")
MAX_PAYLOAD = 4096
INFO, READ, PINS, IDLE = 1, 2, 3, 4
STATUS = {
    1: "invalid request", 2: "request CRC failed", 3: "pin map is not verified",
    4: "invalid or out-of-range address/length", 5: "unsupported command",
    6: "two data-bus samples disagreed", 7: "command unavailable in this build mode",
}


class ProtocolError(Exception):
    """Transport failed or a response cannot be trusted."""


class DeviceError(ProtocolError):
    def __init__(self, status, payload=b""):
        self.status = status
        detail = STATUS.get(status, f"unknown device status {status}")
        if status == 6 and len(payload) == 4:
            detail += f" at byte offset 0x{U32.unpack(payload)[0]:x}"
        super().__init__(detail)


@dataclass(frozen=True)
class Frame:
    command: int
    status: int
    request_id: int
    offset: int
    payload: bytes


def encode_frame(command, request_id, offset=0, payload=b"", status=0):
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("payload exceeds 4096 bytes")
    header = HEADER.pack(MAGIC, VERSION, command, status, request_id, offset, len(payload))
    body = header + payload
    return body + U32.pack(zlib.crc32(body))


class Client:
    def __init__(self, transport, timeout=3.0, retries=0):
        self.transport = transport
        self.timeout = timeout
        self.retries = retries
        self.request_id = 0
        self.events = []

    def _read_exact(self, count, deadline):
        result = bytearray()
        while len(result) < count:
            if time.monotonic() >= deadline:
                raise ProtocolError(f"response timed out ({len(result)}/{count} bytes in current field)")
            piece = self.transport.read(count - len(result))
            if piece:
                result.extend(piece)
        return bytes(result)

    def _read_frame(self, deadline):
        magic = bytearray()
        discarded = 0
        while bytes(magic) != MAGIC:
            magic += self._read_exact(1, deadline)
            if len(magic) > 4:
                del magic[0]
                discarded += 1
            if discarded > 8192:
                raise ProtocolError("too much non-protocol data before response")
        if discarded:
            # Do not let a stale banner or corrupt frame pass as clean transport.
            self.events.append({"kind": "resynchronization", "discarded_bytes": discarded})
        header = MAGIC + self._read_exact(HEADER.size - 4, deadline)
        _, version, command, status, request_id, offset, length = HEADER.unpack(header)
        if version != VERSION:
            raise ProtocolError(f"unsupported protocol version {version}")
        if length > MAX_PAYLOAD:
            raise ProtocolError(f"oversize response ({length} bytes)")
        payload = self._read_exact(length, deadline)
        received_crc = U32.unpack(self._read_exact(4, deadline))[0]
        if zlib.crc32(header + payload) != received_crc:
            raise ProtocolError("response CRC failed")
        return Frame(command, status, request_id, offset, payload)

    def exchange(self, command, offset=0, payload=b""):
        for attempt in range(self.retries + 1):
            self.request_id = (self.request_id % 0xffffffff) + 1
            request = encode_frame(command, self.request_id, offset, payload)
            try:
                deadline = time.monotonic() + self.timeout
                sent = 0
                while sent < len(request):
                    if time.monotonic() >= deadline:
                        raise ProtocolError("request write timed out")
                    count = self.transport.write(request[sent:])
                    if count:
                        sent += count
                frame = self._read_frame(deadline)
                if (frame.command, frame.request_id, frame.offset) != (command, self.request_id, offset):
                    raise ProtocolError("response command, request ID, or offset does not match")
                if frame.status:
                    raise DeviceError(frame.status, frame.payload)
                return frame.payload
            except DeviceError as exc:
                self.events.append({"kind": "device_error", "offset": offset,
                                    "status": exc.status, "error": str(exc)})
                # Unstable chip data is never hidden by automatic retries.
                raise
            except (ProtocolError, OSError) as exc:
                self.events.append({"kind": "transport_error", "offset": offset,
                                    "attempt": attempt + 1, "error": str(exc)})
                if attempt == self.retries:
                    raise
                # Let the firmware's 1 s partial-request timeout expire before
                # clearing stale replies and issuing a fresh request ID.
                time.sleep(1.1)
                self.transport.reset_input_buffer()
        raise AssertionError("unreachable")

    def info(self):
        try:
            data = json.loads(self.exchange(INFO).decode("utf-8"))
        except (UnicodeError, ValueError) as exc:
            raise ProtocolError(f"invalid INFO JSON: {exc}") from exc
        if not isinstance(data, dict):
            raise ProtocolError("INFO must be a JSON object")
        for key in ("mode", "pinmap_verified", "addressable_bytes", "max_read_bytes", "serialization"):
            if key not in data:
                raise ProtocolError(f"INFO is missing {key}")
        capacity = data["addressable_bytes"]
        if (data["mode"] not in ("unconfigured", "empty-socket", "acquire")
                or type(data["pinmap_verified"]) is not bool
                or data["pinmap_verified"] != (data["mode"] == "acquire")
                or type(capacity) is not int or not 2 <= capacity <= (1 << 24)
                or capacity & (capacity - 1)
                or type(data["max_read_bytes"]) is not int
                or not 2 <= data["max_read_bytes"] <= MAX_PAYLOAD
                or data["max_read_bytes"] % 2
                or data["serialization"] != "word-msb-first"):
            raise ProtocolError("unsupported or inconsistent INFO mode, address range, read size, or serialization")
        return data

    def read(self, offset, length):
        if offset < 0 or offset > 0xffffffff or offset % 2 or length % 2 or not 2 <= length <= MAX_PAYLOAD:
            raise ValueError("READ needs an even offset and an even length of 2..4096")
        data = self.exchange(READ, offset, U32.pack(length))
        if len(data) != length:
            self.events.append({"kind": "short_payload", "offset": offset,
                                "expected": length, "received": len(data)})
            raise ProtocolError(f"READ returned {len(data)} bytes; expected {length}")
        return data

    def pins(self, word_address, ce_n=1, oe_n=1):
        data = self.exchange(PINS, payload=struct.pack("<IBB", word_address, ce_n, oe_n))
        if len(data) != 2:
            raise ProtocolError("invalid PINS response length")
        return struct.unpack("<H", data)[0]

    def idle(self):
        if self.exchange(IDLE):
            raise ProtocolError("unexpected IDLE payload")
