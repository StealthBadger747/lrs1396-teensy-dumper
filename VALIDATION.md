# Software validation — 2026-11-04

Hardware configuration intended for this implementation: Teensy 4.1,
RT-TSOP56-A V1.1, off-board LRS1396. A real Teensy 4.1 was programmed and tested
with USB-only firmware on 2026-11-04. No LRS1396 flash array was read and no
physical chip/fixture mapping was established.

## Builds

- Arduino CLI: `1.5.2-rc.1`, commit `fef6e48df`.
- PJRC Teensy core: `teensy:avr@1.62.0`.
- PJRC ARM compiler package: `15.2.1`.
- Target: `teensy:avr:teensy41:usb=serial,speed=600,opt=o2std,keys=en-us`.
- Default unconfigured firmware: compiled successfully, no sketch warnings.
- Separate empty-socket firmware: compiled successfully, no sketch warnings.
- Acquisition branch: compiled successfully using a **simulated-only** 56-row
  map in a temporary project copy. The actual `build.sh --acquire` path, CSV
  validation and build-manifest verification passed. Its temporary binary was
  discarded; it is not an actual chip map or an upload artifact. Log:
  `build/acquisition-compile-check.txt`.
- Source snapshots, tool versions, checksums, and build logs are under `build/`.

The PJRC udev rule was installed during the first hardware connection. The
direct PJRC command-line loader was compiled locally with its USB dependency.

## Automated checks

`python3 -m unittest discover -s teensy_dumper/tests -v`

Result for **v1.1.1**: **24 tests passed**, 9.868 seconds. These include the actual `.ino`
running against simulated GPIO and USB, a complete 4,194,304-byte capture,
address-boundary/byte-order checks, reversed acquisition of a nonzero-offset
window, safe startup latches, data input-only checks, idle bus during normal
USB replies, and diagnostic lease expiry. Error cases cover bad/truncated frames,
wrong IDs/offsets, oversized/partial requests, unstable chip data, failed and
interrupted acquisitions, retries, blank data, and overwrite refusal.

New checks cover incomplete/contradictory wiring records, a write-enable tie
to ground, stale source, altered HEX, wrong-mode upload records, changed wiring
after compilation, and explicit USB-only preparation. Protocol checks reject
zero request IDs and inconsistent INFO mode/verification/range/read-size fields.

The actual sketch simulator also processed deterministic malformed/noise
streams in all three modes: 149,369 bytes (default), 151,487 bytes (diagnostic)
and 148,978 bytes (acquisition), with no parser crash or GPIO invariant failure
in the preceding v1.1.0 audit.
These builds used stack protection and standard-library assertions. An attempted
ASan/UBSan build could not link because this host lacks the sanitizer runtimes;
no sanitizer-clean result is claimed.

An additional integration check used **actual pyserial 3.5 and the CLI as a
separate process**, connected through a Linux pseudo-terminal to the real sketch
simulator. INFO for **v1.1.0** and a 10,000-byte reverse-order capture at `0x10000`
passed; captured bytes, manifest state, and SHA-256 matched the simulated image.
The temporary simulated captures were removed.

`bash -n` passed for both build/upload scripts. The Python modules compile, the
CLI help works, and serial-port enumeration works with the installed virtual
environment.

## Audit changes

- Upload previously accepted any existing HEX in its mode directory. It now
  verifies a record binding the exact HEX, source, target and mode; acquisition
  also binds the complete recorded wiring. Arduino CLI receives the exact
  verified HEX file rather than an artifact directory.
- The previous default build could become acquisition firmware after manually
  editing mode flags. Default now explicitly forces USB-only; empty-socket and
  acquisition are distinct explicit builds.
- Request ID zero, forbidden by the documented protocol, is now rejected.
- The host now rejects inconsistent INFO modes, non-boolean verification,
  unsupported address geometry and odd maximum read sizes.
- Empty-socket input sampling now waits for the access interval after changing
  test levels.

Current default and diagnostic build records were checked successfully.

## First real hardware connection

The initial v1.1.0 upload exposed a real USB startup race: the Teensy core's
Serial bool remains false for 15 ms after DTR rises. An immediate request was
consumed, then its response was dropped as disconnected. A delayed request
succeeded, confirming the cause against the installed core source.

Firmware **v1.1.1** queues incoming bytes until Serial is ready. The host also
allows a 50 ms initial ready interval. A regression test simulates a delayed
USB-ready transition. The USB-only image was uploaded with PJRC's official
`teensy_loader_cli` v2.3, source commit
`03fca4156c244c7ad36bd368cf6e24531dbd566a`.

On the real board at `/dev/ttyACM0`:

- Ten immediate open/INFO exchanges passed **without a host warm-up delay**.
- Firmware reports `lrs1396-readonly-1.1.1`, mode `unconfigured`, map unverified.
- READ returned status 3, PINS returned status 7, and IDLE succeeded.
- The normal capture CLI INFO command passed with the updated host transport.

The exact HEX hash and INFO response are in
[hardware_checks/usb_only_2026-11-04.json](hardware_checks/usb_only_2026-11-04.json).
The package manager reported that installing `libusb-compat-0.1-devel` and its
runtime invalidated a queued offline system-update transaction; rescheduling
that system update was outside the hardware task.

## Bench work remaining

The physical chip/adapter pin maps, voltage compatibility, fixed control ties,
socket contact quality, real read timing, device capacity, and repeatability of
actual flash bytes have not been measured. Default firmware inhibits reads and
bus GPIO configuration until the map is verified. The first connection should
be Teensy USB only, with fixture and chip disconnected.

The software supplies [WIRING.md](WIRING.md), a 39-signal
[HARNESS.csv](HARNESS.csv), and a 56-lead wiring-record validator. Physical chip
and fixture columns remain blank. The Xeltek profiles support a 4 MiB x16 flash
region, but this has not yet been verified by an actual target acquisition.
