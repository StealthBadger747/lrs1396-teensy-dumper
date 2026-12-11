# LRS1 protocol, version 1

USB CDC Serial carries binary request/response frames. There are no unsolicited
banners. All numeric fields are little-endian except sampled flash-word bytes.

| Byte | Size | Field |
|---|---|---|
| 0 | 4 | ASCII `LRS1` |
| 4 | 1 | Version: 1 |
| 5 | 1 | Command |
| 6 | 2 | Status; must be zero in requests |
| 8 | 4 | Nonzero host request ID, echoed in response |
| 12 | 4 | Chip byte offset, echoed in response |
| 16 | 4 | Payload size, excluding header/CRC |
| 20 | N | Payload |
| 20+N | 4 | CRC-32/ISO-HDLC of the entire header and payload |

CRC uses reflected polynomial `0xEDB88320`, initial and final XOR `0xFFFFFFFF`;
it matches Python `zlib.crc32`. The ASCII `123456789` check value is `0xCBF43926`.
Requests accept at most 16 payload bytes; responses at most 4096. The firmware
resynchronizes on magic and discards partial requests after 1000 ms without
another byte. USB response writes time out after 2000 ms without progress.

| Command | Value | Request | Successful response |
|---|---|---|---|
| INFO | 1 | Offset 0, empty payload | UTF-8 JSON with mode, build, map, GPIOs, timing, address limit |
| READ | 2 | Header offset = byte address; payload `uint32` byte count | Exactly that many flash bytes |
| PINS | 3 | Offset 0; payload `uint32` word address, `uint8` CE#, `uint8` OE# | `uint16` sampled input bus |
| IDLE | 4 | Offset 0, empty payload | Empty; CE#/OE# high and address outputs zero |

READ requires an even offset and even count from 2 through 4096. The range must
fit the configured address width without overflow. A byte offset is converted
to flash word address by shifting right once. Each word is serialized as D15..D8
then D7..D0, regardless of CPU/file byte-lane conventions. Data inputs have no
pull or keeper enabled during acquisition.

Each word is sampled twice with a delay between samples. A disagreement rejects
the entire chunk: status 6 carries the offending chip byte offset as `uint32`;
no partial success payload is returned. The host never retries this condition.

PINS is available only in the separate empty-socket mode. CE#/OE# levels are
0=low and 1=high, and remain set for a 1500 ms lease that must be renewed.
Disconnect, lease expiry, IDLE, or another command disables the flash outputs.
Expiry disables CE#/OE#; IDLE additionally zeroes the address outputs. A PINS
reply deliberately occurs while the test levels are held; READ replies occur
only after both controls are inactive.

| Status | Meaning |
|---|---|
| 0 | Success |
| 1 | Malformed request, incorrect version, or oversize request |
| 2 | Request CRC mismatch |
| 3 | Acquisition pin map not verified |
| 4 | Invalid range, alignment, count, or diagnostic level |
| 5 | Unsupported command |
| 6 | Two memory samples disagreed; payload is failing byte offset |
| 7 | Command unavailable in current firmware mode |

Default mode is `unconfigured`: INFO/IDLE work; no bus GPIO is configured and
READ/PINS are rejected. `empty-socket` enables PINS but rejects READ. `acquire`
enables READ but rejects PINS. No mode has a write-enable GPIO, drives a data pin,
or emits a flash command write cycle. An INFO address limit is configuration
metadata, never a physical-capacity detection result.
