# Teensy 4.1 bench wiring

**2026-11-06 update:** the [chip signal pinout](LRS1396_PINOUT.md) is now known
from Triton's exact-LRS1396 schematic. [HARNESS.csv](HARNESS.csv) includes those
vendor chip-lead numbers with the existing Teensy GPIO allocation. Its fixture
contacts are still unverified.

The chip is **out** of the RT socket. Use the [larger socket-tail shortcut](RT_SOCKET_SHORTCUT.md)
for the next passive checks; the older seated-chip/CPU tracing procedure is
historical. Keep the fixture isolated and USB disconnected during those checks.

Chip/socket orientation, physical harness routing and the complete safe
read-mode VPP/power arrangement remain unfinished. The USB-only Teensy build
is unchanged; these source-derived chip assignments do not enable acquisition.
The older component/power guidance below is a reference pending review against
the new operating-profile evidence.

The newly supplied two-sided adapter photographs now have consistent
[probing locators and a measurement sheet](FIXTURE_PHOTO_MAP.md). These label
physical positions for continuity testing; they do not assign electrical roles.

## Green breakout to Teensy 4.1, in physical order

View both boards from the component side. Put the Teensy's USB connector at
the top and its SD slot at the bottom. Hold the green breakout with its text
upright and pins 1 and 56 at the top. Follow each edge from top to bottom.
Each list pairs one for one with the list beside it.

| Teensy edge | Teensy GPIOs | Green breakout pads |
| --- | --- | --- |
| Left, first | 0 | 56 (from the breakout's right side) |
| Left, upper | 1–11 | 1–8, 10, 19–20 |
| Left, lower | 24–31 | 21–28 |
| Right, upper | 23, 22, 21, 20, 19, 18, 17, 16, 15, 14 | 52, 51, 50, 49, 48, 47, 46, 45, 42, 41 |
| Right, lower | 41, 40, 39, 38, 37, 36, 35, 34, 33 | 40, 39, 38, 37, 36, 35, 33, 30, 29 |

On the left, skip GPIO 12 and the 3.3 V position before GPIO 24. On the right,
skip GPIO 13 (onboard LED) and the GND position before GPIO 41 when routing
the signal wires. GPIO 32 is spare. The [PJRC front pin
card](https://www.pjrc.com/teensy/card11a_rev4_web.pdf) shows the edge order.

[HARNESS.csv](HARNESS.csv) gives the signal name, chip lead and GPIO for each
wire. CE# is breakout 30 to GPIO 34. OE# is breakout 33 to GPIO 35. GPIO 0
and 1 are available because the reader communicates over USB.

| Breakout pads | Fixed connections (Bench-Verified 2026-12-10 on 2007 LX470 LRS1396) |
| --- | --- |
| 15, 16, 18 | WE#, WP#, RESET# held HIGH via `10 kΩ` pull-up to `3.3V` |
| 17 | VPP tied directly to `3.3V` (logic HIGH; no high-voltage VPP) |
| 31, 43, 44 | **All three VCC/VCCQ power pins tied directly to `3.3V`** (critical: leaving 31 or 43 open or behind `10 kΩ` causes the chip to output all `0x0000`!) |
| 32, 54 | Common ground (`GND`), shared with the Teensy |
| 9, 11–14, 34, 53, 55 | Leave open |

Check pad numbering and the soldered connections on the unpowered green
breakout. Use the separate [fixture locators](FIXTURE_PHOTO_MAP.md) for the
black RT adapter.

## Parts and physical assembly

For a short bench harness, prepare:

- The Teensy 4.1 and the numbered green TSOP56 breakout.
- Soldered headers and a labeled protoboard/breakout for the fixture connections.
  Inspect for solder bridges; avoid a loose bundle at the fine-pitch socket.
- Thirty-nine **1 kΩ series resistors**, one in each address, data and CE#/OE#
  connection. They reduce fault current and ringing. They are not level shifters
  and do not make a wrong supply/pinout safe.
- **10 kΩ pull-ups at the target end** on the verified flash CE#, OE#, and WE#
  nets, connected to the target's own supply. The CE/OE resistors must remain
  on the chip side of their series resistors.
- **100 nF ceramic decoupling** at each verified target supply connection, plus
  approximately **4.7 µF** across the target supply and ground near the socket.
- Short wires, preferably around 10 cm or less, with ground returns alongside
  signal groups. The deliberately slow 2 µs software timings tolerate this
  harness; actual logic levels and reads still require bench verification.

The resistor/capacitor values and wire length are conservative bench design
choices, not LRS1396 datasheet requirements recovered from the software.

```mermaid
flowchart LR
    PC[Computer] -->|Micro-B USB| T[Teensy 4.1]
    T -->|Address and CE#/OE# GPIOs| R[1 kΩ per signal]
    R --> M[Measured fixture connections]
    M --> C[LRS1396 socket]
    C -->|D0–D15 through 1 kΩ each| T
    V[Verified target supply] -->|10 kΩ each| P[CE#, OE#, WE#]
    P --> C
    G[Common ground] --- T
    G --- C
```

WE# has **no Teensy GPIO**. Hold the verified active-low write-enable net HIGH
in hardware. Determine every other enable/reset/mode/protection/programming
supply connection from the original board or a verified part-specific source.
Any SRAM die must remain deselected. A protection pin alone is not a substitute
for inhibiting WE#. Do not guess the polarity of an unlabelled control.

## Power arrangement

[PJRC specifies](https://www.pjrc.com/store/teensy41.html) 0–3.3 V GPIO levels,
no 5 V tolerance, and up to 250 mA recommended external load on its 3.3 V output.
Neither VIN nor VUSB is a target 3.3 V output. Do not feed an external supply
into the Teensy's 3.3 V pin.

The two recovered Xeltek profiles use nominal target settings of **3.00 V and
3.30 V**. They do not establish an LRS1396 operating range, separate die rails,
or allowable input voltage when unpowered. Record the original motherboard's
memory rail and control ties before selecting the actual power arrangement.

The simplest direct-GPIO arrangement, **conditional on verifying a compatible
3.3 V chip rail and its current requirement**, is to power the target and its
pull-ups from the Teensy's 3.3 V output. This keeps the signal and target supply
rails together. Fit the chip with USB disconnected; then connect USB to power
both. Disconnect USB before removing the chip or changing any wire. There is
no independent target power switch in this arrangement.

Do not combine externally powered memory with unpowered Teensy GPIOs, or keep
Teensy outputs driving an unpowered chip. If the target needs an independent
supply or lower-voltage I/O, complete a buffered/level-shifted interface with
power-off isolation before using it; the direct harness above is not that
interface. Series resistors do not replace isolation.

## Recover the two missing maps

1. With **all original-board power removed, including backup power**, establish
   continuity from the empty LRS footprint to the documented CPU signals. Start
   with CPU ground lead 37, then CS0 lead 85 and RD lead 78. Use
   [CPU_CONTINUITY_GUIDE.md](CPU_CONTINUITY_GUIDE.md), including its package and
   pin-1 checks; these CPU numbers apply only to the FP-176C 176-lead package.
2. Trace A and D lines using [CPU_CONTINUITY_WORKSHEET.csv](CPU_CONTINUITY_WORKSHEET.csv).
   Ground/rail/control contacts require independent checks. A continuity beep
   through another component is not proof of a direct net.
3. With the fixture empty and unpowered, map every TSOP socket contact to its
   accessible base/header/pad. The 48-contact base plus auxiliary connections
   are not assumed to be a straight 56-pin breakout. Check for contacts the
   adapter already shorts together.
4. Enter each physical TSOP lead in [pinmap.csv](pinmap.csv). For A0…A20,
   D0…D15, CE#, and OE#, use the GPIO above in `teensy_gpio_or_tie`. Use
   `TARGET_VCC`, `GND`, or `OPEN` for fixed connections, and `VERIFIED` only
   after recording actual evidence. `NC` means a verified unused contact, not
   an unknown one. Use explicit evidence for every other control's fixed tie.
5. Run `python3 teensy_dumper/wiring.py check`. It checks all 56 rows, missing
   signals, shared/duplicate contacts, GPIO consistency and WE# held HIGH.
   Passing this check verifies the record's consistency, not electrical truth.

## Empty-socket checks and first chip read

Build/upload the empty-socket image **with the loose chip outside the fixture**:

```sh
teensy_dumper/build.sh --diagnostic
teensy_dumper/upload.sh /dev/ttyACM0 --diagnostic
teensy_dumper/.venv/bin/python teensy_dumper/capture.py pins --socket-empty --address 1 --hold 15
```

Check which measured contact is HIGH. Repeat word addresses 2, 4, 8, etc.
through `0x100000`, and use `--ce low` / `--oe low` to check the controls.
For data inputs, temporarily fit a 10 kΩ pull-down on the input being checked,
then apply the matched 3.3 V rail through its 1 kΩ resistor. Only its matching
reported data bit should change. Other floating inputs are not meaningful.
Remove temporary test loads before fitting the chip.

Measure at the socket: supply and ground, WE# HIGH, CE#/OE# inactive HIGH, and
every other fixed control at its established level. Confirm safe pull-up levels
during MCU reset and reprogramming. Diagnostic CE/OE levels expire after 1.5 s
without renewal; a successful meter test does not validate the chip pinout.

After the mapping and electrical checks, acquisition uses a distinct artifact:

```sh
teensy_dumper/build.sh --acquire
teensy_dumper/upload.sh /dev/ttyACM0 --acquire
```

The acquisition build is currently rejected because the physical CSV is blank.
Upload/check the image with the socket empty, disconnect power, then fit the
chip. Seat it using the socket's confirmed pin-1 orientation, matching the
manufacturer's top-view numbering. Lock the socket gently and inspect lead
alignment before powering the matched-supply setup. Begin with `info`, then
`preview --length 256`. A bad or blank preview is a reason to diagnose the
electrical setup, not to issue flash-reset, ID, erase, or programming commands.

## Preserve and compare independent reads

After a sensible preview, capture the 4 MiB flash region three times. Read the
third pass in descending chunk order; preserve all original files and sidecars.

```sh
mkdir -p teensy_dumper/captures
teensy_dumper/.venv/bin/python teensy_dumper/capture.py dump teensy_dumper/captures/read-1.bin --length 0x400000
teensy_dumper/.venv/bin/python teensy_dumper/capture.py dump teensy_dumper/captures/read-2.bin --length 0x400000
teensy_dumper/.venv/bin/python teensy_dumper/capture.py dump teensy_dumper/captures/read-3.bin --length 0x400000 --reverse
python3 opus-4.8/verify_backup.py teensy_dumper/captures/read-1.bin teensy_dumper/captures/read-2.bin teensy_dumper/captures/read-3.bin --expected-size 0x400000
```

Acceptance requires three matching, nonblank, clean-transport acquisitions with
the recorded hardware map. Repeatability alone cannot rule out a consistently
wrong address/data mapping. The family checksum is additional structural
evidence, not proof of LX470 identity or of every possible region in the package.
Archive `pinmap.csv`, the acquisition `build.json`, the exact firmware HEX and
the electrical bench notes alongside the captures; the firmware's reported
map ID binds its CSV record by hash.
