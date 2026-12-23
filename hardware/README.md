# Hardware / Sprzęt

Board / płytka: **Olimex ESP32-POE-ISO** (WROOM), powered over PoE / zasilana z PoE.

> **Warning / Uwaga.** No warranty, no liability — see the main README. Never connect the RJ12 +12 V to the board.
> Brak gwarancji i odpowiedzialności — patrz główne README. Nigdy nie podłączaj +12 V z RJ12 do płytki.

## Schematics / Schematy

| File / Plik | Stage / Etap |
|---|---|
| [schematic_stage_A.svg](schematic_stage_A.svg) | A — listening only, original module stays plugged in / tylko odsłuch, moduł zostaje wpięty |
| [schematic_stage_B.svg](schematic_stage_B.svg) | B — board replaces the module (**untested**) / płytka zamiast modułu (**nie testowane**) |
| [schematic_combined.svg](schematic_combined.svg) | both on one sheet / oba na jednym arkuszu |

Schematic labels are in Polish. / Opisy na schematach są po polsku.

## RJ12 lines / Linie RJ12

Pin names follow the solder pads of the module's socket: top row T1–T3, bottom row B1–B3.
Oznaczenia wg pól lutowniczych gniazda modułu: górny rząd T1–T3, dolny B1–B3.

| Pin | EN | PL |
|---|---|---|
| T1, B1 | +12 V — do not connect | +12 V — nie podłączać |
| T2, T3 | ground (measured 0 V against the module's ground) | masa (zmierzone 0 V względem masy modułu) |
| B2 | controller → module, about 3.3 V, idle low | sterownik → moduł, ok. 3,3 V, spoczynek niski |
| B3 | module → controller, about 8 V, idle low | moduł → sterownik, ok. 8 V, spoczynek niski |

## Stage A — listening / Etap A — odsłuch (built / zbudowany)

| Connection / Połączenie | Parts / Części |
|---|---|
| B2 → GPIO32 | R2 1 kΩ in series / szeregowo |
| B3 → GPIO33 | divider / dzielnik: R5 10 kΩ from B3, R6 5.1 kΩ to ground / do masy |
| ground / masa | minus of the module's electrolytic capacitor / minus kondensatora elektrolitycznego modułu |

Transmit stays disabled in the firmware. / Nadawanie pozostaje wyłączone w firmware.

**Known problem / Znany problem:** with many controller outputs switched on, frames on B3 are sometimes not received
(the divider leaves little margin, or the ground reference moves). A different divider or reference point may be
needed. / Przy wielu załączonych wyjściach sterownika ramki z B3 bywają nieodbierane (dzielnik zostawia mały zapas
albo przesuwa się punkt odniesienia). Może być potrzebny inny dzielnik lub punkt odniesienia.

## Stage B — replacing the module / Etap B — zamiana modułu (**untested / nie testowane**)

Stage A parts stay. Added / Części z Etapu A zostają. Dochodzą:

| Part / Część | EN | PL |
|---|---|---|
| R1 10 kΩ | pull-up on the B2 input to 3.3 V | podciągnięcie wejścia B2 do 3,3 V |
| T1 NPN (2N3904, BC547 or similar) | transmitter: emitter to ground, collector to B3 | nadajnik: emiter do masy, kolektor do B3 |
| R3 10 kΩ | GPIO4 → base | GPIO4 → baza |
| R4 100 kΩ | base → ground | baza → masa |

Open issues before Stage B / Otwarte sprawy przed Etapem B:

- Ground: T2/T3 of the RJ12 socket (measured 0 V against the module's ground; receiving works with the board grounded there).
  Masa: T2/T3 gniazda RJ12 (zmierzone 0 V względem masy modułu; odbiór działa z masą płytki w tym punkcie).
- TO-92 lead order differs between types: 2N3904 is E-B-C, 2N5249 (CDIL) is E-C-B. Check with a multimeter before soldering.
  Kolejność nóżek TO-92 zależy od typu: 2N3904 to E-B-C, 2N5249 (CDIL) to E-C-B. Sprawdź miernikiem przed lutowaniem.
- Before enabling transmit, B3 against ground must read about 7.5-8 V; near 0 V means T1 conducts permanently.
  Przed włączeniem nadawania B3 względem masy ma mieć ok. 7,5-8 V; blisko 0 V oznacza, że T1 stale przewodzi.
- Never enable transmit while the original module is plugged in (two transmitters on B3).
  Nigdy nie włączaj nadawania, gdy oryginalny moduł jest wpięty (dwa nadajniki na B3).
