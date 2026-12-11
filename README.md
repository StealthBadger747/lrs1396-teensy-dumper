# Sharp LRS1396 Read-Only Teensy 4.1 Firmware Dumper

A safe, **strictly read-only** Teensy 4.1 parallel NOR flash dumper, verified TSOP-56 pinout, and breadboard wiring harness for the **Sharp `LRS1396`** stacked 4 MiB NOR Flash + 512 KiB SRAM package (found in Toyota/Lexus Gen 4 DENSO Multi-Function Displays such as the 2005–2007 Lexus LX470, RX330, and Land Cruiser).

> **Bench-Verified**: Successfully dumped a 2007 Lexus LX470 MFD `LRS1396` across 3 independent reads (forward + reverse), achieving 100% 3-way SHA-256 agreement, valid `0x9E49` firmware checksum, and mathematical verification of all 37 address/data bus lines (`A0..A20`, `D0..D15`).

![Sharp LRS1396 Flash Pinout](LRS1396_FLASH_PINOUT.png)

---

## Key Hardware Discovery (`LRS1396` Power Pins)

Unlike standard single-`VCC` TSOP-56 NOR flash parts, the stacked **Sharp `LRS1396`** requires **all three power pins tied directly to `3.3V`** (no series resistor):

| TSOP-56 Pin | Signal | Required Connection |
|---|---|---|
| **31** | `VCC / F-VCC` | **Direct `3.3V`** |
| **43** | `VCC / S-VCC` | **Direct `3.3V`** |
| **44** | `VCC` | **Direct `3.3V`** |
| **17** | `VPP` | **Direct `3.3V`** |
| **32, 54** | `GND` | **Direct `GND`** |
| **15 (`WE#`), 16 (`WP#`), 18 (`RES#`)** | Hardware write-protect & reset | **`3.3V` via `10 kΩ` pull-up** (never driven by Teensy) |
| **34 (`OE#`), 36 (`F-CE#`)** | Read strobes | Teensy 4.1 GPIO (`36` / `37`) |
| **33 (`S-CE#` / `CS2`)** | Stacked SRAM chip-select | Leave unconnected / deselected (keep Flash-only active) |

> **Warning**: Leaving pin `31` or `43` floating or behind a `10 kΩ` resistor causes the `LRS1396` flash die to silently output `0x0000` on every read even while `CE#`/`OE#` gate the bus.

---

## Safety Architecture

- **Hardware-enforced read-only**: `WE#` (pin 15), `WP#` (pin 16), and `RES#` (pin 18) are tied HIGH to `3.3V` through `10 kΩ` pull-ups and are **never connected to Teensy GPIOs**.
- **No flash command writes**: The Teensy firmware (`lrs1396_readonly/lrs1396_readonly.ino`) never issues erase/program sequences; `D0..D15` remain inputs throughout acquisition.
- **Chunked CRC-32 USB protocol**: Reads 2,097,152 × 16-bit words (4,194,304 bytes) in CRC-32 verified frames with optional reverse-order acquisition (`--reverse`) to catch thermal or address-line faults.

---

## Repository Contents

- [`LRS1396_PINOUT.md`](LRS1396_PINOUT.md) & [`LRS1396_FLASH_PINOUT.svg`](LRS1396_FLASH_PINOUT.svg) — Complete bench-verified TSOP-56 pinout and signal verification notes.
- [`WIRING.md`](WIRING.md) — Step-by-step Teensy 4.1 + TSOP-56 breakout breadboard wiring guide.
- [`pinmap.csv`](pinmap.csv) / [`chip_signal_pinout.csv`](chip_signal_pinout.csv) / [`HARNESS.csv`](HARNESS.csv) — Machine-readable pin mapping tables validated by `wiring.py`.
- [`lrs1396_readonly/`](lrs1396_readonly/) — Teensy 4.1 read-only acquisition firmware (`lrs1396_readonly.ino`, `pinmap.h`, `protocol.h`).
- [`capture.py`](capture.py) / [`protocol.py`](protocol.py) / [`wiring.py`](wiring.py) — Host Python capture, CRC verification, and pinmap validator.
- [`PROTOCOL.md`](PROTOCOL.md) & [`VALIDATION.md`](VALIDATION.md) — Serial framing protocol and multi-read verification procedure.
- [`tests/`](tests/) — Host simulator & unit tests for the Teensy firmware, pinmap validation, and protocol framing.

---

## Quick Start

### 1. Validate Pinout & Generate Header
```bash
python3 wiring.py check
```

### 2. Build & Flash Teensy 4.1
```bash
./build.sh --acquire
./upload.sh build/acquire/lrs1396_readonly.ino.hex
```
*(Or flash directly with `teensy_loader_cli --mcu=TEENSY41 -s -v build/acquire/lrs1396_readonly.ino.hex`.)*

### 3. Capture 3 Independent Reads (Forward + Reverse)
```bash
pip install -r requirements.txt

python3 capture.py --port /dev/ttyACM0 --out captures/read-1.bin
python3 capture.py --port /dev/ttyACM0 --out captures/read-2.bin --reverse
python3 capture.py --port /dev/ttyACM0 --out captures/read-3.bin

sha256sum captures/read-1.bin captures/read-2.bin captures/read-3.bin
```
All three SHA-256 digests must be **100% identical**.

---

## Running the Test Suite
```bash
python3 -m unittest discover -s tests -v
```

---

## Legal / Firmware Note
This repository contains **only** the open-source hardware documentation, pinouts, Teensy 4.1 reader firmware, and capture utilities. No proprietary or copyrighted OEM firmware dumps are included.
