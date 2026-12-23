# TECH L-7 controller: RS port protocol and a local ESPHome interface

**English** | [Polski](README.pl.md)

Reverse-engineered protocol of the RS (RJ12) port that connects a TECH Sterowniki **L-7** underfloor-heating
controller with its **ST-505** internet module, plus hardware and ESPHome firmware for an
**Olimex ESP32-POE-ISO** that reads zone temperatures locally, without the vendor cloud.

## Disclaimer

- This is an **independent reverse-engineering project**. It is not affiliated with, endorsed by, or supported by
  TECH Sterowniki or Olimex. All names and trademarks belong to their owners.
- Everything here was worked out by observing the author's own device. It may be incomplete or wrong, and it may not
  apply to other hardware or firmware versions.
- **No warranty of any kind.** Everything is provided "as is".
- **The author accepts no liability** for any damage, including damaged controllers, modules or boards, a heating
  system that stops working, frozen or overheated rooms, lost warranty, or any other loss. You connect things to
  your heating controller entirely at your own risk.
- The RJ12 socket carries +12 V. A wiring mistake can destroy the ESP32 board or the controller.

## Status

| Part | State |
|---|---|
| Protocol specification | complete for normal operation; open questions listed in section 9 |
| Stage A — listening in parallel with the original module (read-only) | built and running |
| Stage B — the board replaces the module (read and write) | firmware compiles; **never flashed or tested on hardware** |
| Stage C — the board between controller and module (cloud kept) | idea only |

## Contents

| Path | What |
|---|---|
| [docs/protocol.md](docs/protocol.md) | protocol specification (English) |
| [docs/protokol.pl.md](docs/protokol.pl.md) | protocol specification (Polish) |
| [hardware/](hardware/) | wiring, parts and schematics for the Olimex ESP32-POE-ISO |
| [firmware/](firmware/) | ESPHome configuration generator and C++ sources |
| [tools/](tools/) | Python tools for analysing recorded traffic |

## Quick facts

- 9600 baud, 8N1, inverted polarity; two one-way lines (controller → module about 3.3 V, module → controller about 8 V).
- Framed binary transport with CRC16-MCRF4XX carrying ASCII messages such as
  `<LISTWY|1.0.0|0|1109,99,101,0,217,220,1,0,...>` (zone, temperature ×10, setpoint ×10, state).
- The controller polls about 15 times per second; the module must answer within a few milliseconds.
- The controller sends its next message only after the module acknowledges the previous one.

Zone names in this repository are placeholders ("Zone 1" … "Zone 5"). Code comments and firmware entity names are in
Polish.

## License

MIT — see [LICENSE](LICENSE).
