# LRS1396 flash-interface pinout — recovered 2026-11-06

**We now have a manufacturer-published, chip-specific signal pinout.**
Triton's TST-D40/TS56-L16 page identifies **LRS1396 as its sole supported
chip** and links the actual adapter circuit schematic. The site works over
plain HTTP; the earlier HTTPS failure hid that link.

- [Original exact-chip adapter page](http://www.triton-prog.ru/panel/ts56_l16.html)
- [Original LRS1396/L16 circuit schematic](http://www.triton-prog.ru/panel/images/tst-d40-ts56-l16.gif)
- [Local original L16 schematic](../programmer_research/pinout_resolution_2026-11-06/triton/tst-d40-ts56-l16.gif)
- [Second original D48/SA628-B178 schematic](http://www.triton-prog.ru/panel/images/tst-d48-ts56-lrs.gif)
- [Local second schematic](../programmer_research/pinout_resolution_2026-11-06/triton/extracted/app/Panels/tst-d48-ts56-lrs.gif)
- [Readable pin diagram](LRS1396_FLASH_PINOUT.svg)
- [Machine-readable signal table](chip_signal_pinout.csv)

The L16 diagram names all 46 connected leads below. The second drawing
corroborates the bus/power positions and also shows the seven positions omitted
from the first. WP# and RES# names come from L16; their D48 symbol positions
are connected but unnamed. It was independently
recovered from the manufacturer's current installer and its public GIF has
the same hash. Three other contacts have optional links in the second adapter;
these are not documented LRS1396 link settings.

This establishes **chip lead → flash-interface signal**. It does not yet
establish **chip lead → your RT adapter header**, or the chip's absolute voltage limits. Its nominal read-supply and initial control states
have now also been recovered from the exact-chip software profile below. The production `pinmap.csv` remains an unverified physical
harness worksheet. Firmware acquisition stays disabled until those remaining
hardware details are resolved.

## Fast reference

Pin numbers below are **physical TSOP56 chip leads**, not Teensy GPIOs, E/N
header locators, or SL/SR socket locators. Match the real package index before
translating this drawing to the chip's orientation in a photo. Printed text
orientation alone does not establish pin 1.

The flash interface uses **21 word-address lines, 16 data lines, CE# and OE#**:
39 GPIOs in the existing reader. Add **WE#, WP#, RES#, VPP, VCC and two GND
connections** for 46 connected chip leads in the L16 reference adapter.
The other ten leads have no connection in that adapter. They do not require
mapping for a reproduction of that reference circuit; this is not a claim
that every one is intrinsically unbonded silicon.

`#` means the schematic draws an active-low bar. Bus names refer to flash
word addresses; A0 selects the next 16-bit word, not the next byte.

| Signal | Chip lead | Planned Teensy GPIO |
| --- | ---: | ---: |
| A0 | 29 | 33 |
| A1 | 28 | 31 |
| A2 | 27 | 30 |
| A3 | 26 | 29 |
| A4 | 25 | 28 |
| A5 | 24 | 27 |
| A6 | 23 | 26 |
| A7 | 22 | 25 |
| A8 | 8 | 8 |
| A9 | 7 | 7 |
| A10 | 6 | 6 |
| A11 | 5 | 5 |
| A12 | 4 | 4 |
| A13 | 3 | 3 |
| A14 | 2 | 2 |
| A15 | 1 | 1 |
| A16 | 56 | 0 |
| A17 | 21 | 24 |
| A18 | 20 | 11 |
| A19 | 19 | 10 |
| A20 | 10 | 9 |
| D0 | 35 | 36 |
| D1 | 37 | 38 |
| D2 | 39 | 40 |
| D3 | 41 | 14 |
| D4 | 45 | 16 |
| D5 | 47 | 18 |
| D6 | 49 | 20 |
| D7 | 51 | 22 |
| D8 | 36 | 37 |
| D9 | 38 | 39 |
| D10 | 40 | 41 |
| D11 | 42 | 15 |
| D12 | 46 | 17 |
| D13 | 48 | 19 |
| D14 | 50 | 21 |
| D15 | 52 | 23 |
| CE# | 30 | 34 |
| OE# | 33 | 35 |

| Remaining connection | Chip lead(s) | What is established |
| --- | --- | --- |
| WE# | 15 | Active-low write enable; keep inactive for a reader |
| WP# | 16 | Active-low write-protect signal; vendor initial profile holds HIGH |
| VPP | 17 | Programming-supply pin; initial profile logic HIGH, programming-voltage switch OFF |
| RES# | 18 | Active-low reset; vendor initial profile holds HIGH |
| VCC / VCCQ | 31, 43, 44 | **Bench-verified 2026-12-10**: all three pins (`31`, `43`, `44`) must be tied directly to `3.3V` (matching Xeltek `USBALGO2_fw640_s3` class-1 channels 30/42/43). Leaving `31` or `43` open or behind a `10 kΩ` resistor causes `LRS1396` to drive `0x0000` on all reads. |
| GND | 32, 54 | Both named ground connections |
| Unconnected in bench-verified read wiring | 9, 11, 12, 13, 14, 34, 53, 55 | Leave open |

## Complete 56-position table

“Unused” describes the reference adapter connection. It does not assign an
undocumented function to the chip. In the second diagram, pins 13, 31 and 43
have optional GND/VCC links; their correct LRS1396 settings are not given there.

| Chip lead | Signal / reference-adapter treatment | Evidence |
| ---: | --- | --- |
| 1 | A15 | Named connection agrees in both diagrams |
| 2 | A14 | Named connection agrees in both diagrams |
| 3 | A13 | Named connection agrees in both diagrams |
| 4 | A12 | Named connection agrees in both diagrams |
| 5 | A11 | Named connection agrees in both diagrams |
| 6 | A10 | Named connection agrees in both diagrams |
| 7 | A9 | Named connection agrees in both diagrams |
| 8 | A8 | Named connection agrees in both diagrams |
| 9 | Unused in L16 | Omitted in L16; unconnected cross in D48 |
| 10 | A20 | Named connection agrees in both diagrams |
| 11 | Unused in L16 | Omitted in L16; unconnected cross in D48 |
| 12 | Unused in L16 | Omitted in L16; unconnected cross in D48 |
| 13 | Unused in L16 | L16 unconnected cross; D48 optional link to GND |
| 14 | Unused in L16 | Omitted in L16; unconnected cross in D48 |
| 15 | WE# | Named connection agrees in both diagrams |
| 16 | WP# | Named in exact-chip L16; connected but unnamed in D48 |
| 17 | VPP | Named connection agrees in both diagrams |
| 18 | RES# | Named in exact-chip L16; connected but unnamed in D48 |
| 19 | A19 | Named connection agrees in both diagrams |
| 20 | A18 | Named connection agrees in both diagrams |
| 21 | A17 | Named connection agrees in both diagrams |
| 22 | A7 | Named connection agrees in both diagrams |
| 23 | A6 | Named connection agrees in both diagrams |
| 24 | A5 | Named connection agrees in both diagrams |
| 25 | A4 | Named connection agrees in both diagrams |
| 26 | A3 | Named connection agrees in both diagrams |
| 27 | A2 | Named connection agrees in both diagrams |
| 28 | A1 | Named connection agrees in both diagrams |
| 29 | A0 | Named connection agrees in both diagrams |
| 30 | CE# | Named connection agrees in both diagrams |
| 31 | Unused in L16 | L16 unconnected cross; D48 optional link to VCC |
| 32 | GND | Named connection agrees in both diagrams |
| 33 | OE# | Named connection agrees in both diagrams |
| 34 | Unused in L16 | Omitted in L16; unconnected cross in D48 |
| 35 | D0 | Named connection agrees in both diagrams |
| 36 | D8 | Named connection agrees in both diagrams |
| 37 | D1 | Named connection agrees in both diagrams |
| 38 | D9 | Named connection agrees in both diagrams |
| 39 | D2 | Named connection agrees in both diagrams |
| 40 | D10 | Named connection agrees in both diagrams |
| 41 | D3 | Named connection agrees in both diagrams |
| 42 | D11 | Named connection agrees in both diagrams |
| 43 | Unused in L16 | L16 unconnected cross; D48 optional link to VCC |
| 44 | VCC | Named connection agrees in both diagrams |
| 45 | D4 | Named connection agrees in both diagrams |
| 46 | D12 | Named connection agrees in both diagrams |
| 47 | D5 | Named connection agrees in both diagrams |
| 48 | D13 | Named connection agrees in both diagrams |
| 49 | D6 | Named connection agrees in both diagrams |
| 50 | D14 | Named connection agrees in both diagrams |
| 51 | D7 | Named connection agrees in both diagrams |
| 52 | D15 | Named connection agrees in both diagrams |
| 53 | Unused in L16 | Omitted in L16; unconnected cross in D48 |
| 54 | GND | Named connection agrees in both diagrams |
| 55 | Unused in L16 | Omitted in L16; unconnected cross in D48 |
| 56 | A16 | Named connection agrees in both diagrams |

## Exact-chip software profile: independent cross-check

The vendor definitions were decoded without executing the programmer app.
Both compressed files pass zlib checksum/EOF validation with no trailing bytes.
The L16 LRS1396 record is at decoded `.chs` offset **0xC60300**.

Its encoded bus assignments were matched to the vendor's published DIP40
port diagram and the actual L16 circuit: **all 16 data bits, 21 address bits,
and CE#/OE# match**. The upper six addresses reuse lower address outputs
through the L16 adapter's 74HC273 latch; a Teensy with 21 direct address
outputs does not need that latch.

The nominal VCC read field is `0x1A × 0.125 V = 3.25 V`. Its initial control
profile decodes as:

| Chip lead | Role | Initial profile state |
| ---: | --- | --- |
| 15 | WE# | HIGH |
| 16 | WP# | HIGH |
| 17 | VPP | Logic HIGH; programming-voltage switch OFF |
| 18 | RES# | HIGH |
| 30 | CE# | HIGH / inactive |
| 33 | OE# | HIGH / inactive |
| 44 | VCC | Supply switch ON; nominal read setting 3.25 V |

This is a **static initial-profile result**, not a captured chip read or a
Sharp operating-limit table. The subsequent compiled vendor read algorithm
was not traced. The programmer's internal VPP generator is separate from
its per-pin switch; an internal generator setting does not establish voltage
applied to the chip.

The earlier working inference “VPP LOW” used the wrong register order and is
withdrawn. The bundled help explicitly orders the masks as **1C,19,18,1A,1B**.
Independent root review confirms VPP's initial logic HIGH and its generator
switch OFF. No physical connection or power action used the earlier inference.

- [Triton profile decoding and source report](../programmer_research/pinout_resolution_2026-11-06/triton/FINDINGS.md)
- [Reproducible 39-signal profile check](../programmer_research/pinout_resolution_2026-11-06/triton/verify_l16_profile.py)
- [Independent root decoding/control review](../programmer_research/pinout_resolution_2026-11-06/root_profile_review.json)

## What changed in the investigation

The old open-source NORway code has no LRS1396 device profile. Its Python host
recognizes Spansion, Samsung and Macronix; a matching-looking TSOP56 socket
board did not establish Sharp compatibility. See the [source audit](../programmer_research/pinout_resolution_2026-11-06/opensource/FINDINGS.md).

The actual breakthrough was the Triton manufacturer's **HTTP** adapter page
and public schematic, followed by its downloadable software's adapter image.
No original chip read, GPIO drive, vendor executable execution or firmware
upload was performed to obtain this result.

The L16 schematic's small A8 digit is **8**, independently checked using a
pixel-enlarged crop and the second diagram. It is not 9. No drawing conflict
remains. [Transcription review](../programmer_research/pinout_resolution_2026-11-06/triton/transcription_review.json)
records this check.

## Remaining work before an actual dump

1. Resolve chip/package orientation in the actual fixture.
2. Use the [socket-tail shortcut](RT_SOCKET_SHORTCUT.md) or a verified 0.5 mm
   breakout to connect the known signals without reconstructing all 56 RT
   header routes.
3. Finish the actual target-supply and control wiring using the recovered
   initial-profile evidence above. Confirm the real harness levels and logic
   compatibility before powering the chip; the profile is not a datasheet
   operating-limit specification.
4. Record and check the physical harness, then build the acquisition firmware.

The motherboard's 37 bus traces no longer need to be measured just to discover
the flash signal pin numbers. It may still supply useful voltage/orientation
confirmation if the software evidence does not finish that part.

## Source integrity

- L16 original GIF SHA-256: `1a8cec561d326fa3c4eb4caa5e17dc94003717614495f89ff04b544b0de33d02`
- D48 original GIF SHA-256: `faa452e21986d78d6f38f3e934f0bf80b61e56e0b4d95bce98a80587eda39e4d`
- [Complete Triton acquisition/transcription report](../programmer_research/pinout_resolution_2026-11-06/triton/FINDINGS.md)
- [Xeltek corroboration and remaining power boundary](../programmer_research/pinout_resolution_2026-11-06/xeltek/FINDINGS.md)
