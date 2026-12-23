# Firmware (ESPHome)

**EN.** `gen_yaml.py` generates the ESPHome configuration; the `.h` files are included by it. Code comments and
entity names are in Polish.

**PL.** `gen_yaml.py` generuje konfigurację ESPHome; pliki `.h` są przez nią dołączane.

```bash
python3 gen_yaml.py > tech-l7.yaml            # Stage A / Etap A: listening only / tylko odsłuch
python3 gen_yaml.py --etap-b > tech-l7b.yaml  # Stage B / Etap B: replaces the module / zamiast modułu (UNTESTED / NIE TESTOWANE)
esphome compile tech-l7.yaml
```

| File / Plik | EN | PL |
|---|---|---|
| `gen_yaml.py` | config generator; zone names and ids in `ZONES` at the top | generator; nazwy i id stref w `ZONES` na początku |
| `tech-l7.yaml`, `tech-l7b.yaml` | generated output, for reference | wynik generatora, poglądowo |
| `tech_rs.h` | framing, CRC, record parser, command builders | ramki, CRC, parser rekordów, budowanie komend |
| `tech_link.h` | link layer and module emulation | warstwa łącza i emulacja modułu |
| `tech_link_task.h` | FreeRTOS task answering the controller within milliseconds | zadanie FreeRTOS odpowiadające sterownikowi w milisekundy |
| `tech_dbg_net.h` | raw frame log over TCP (port 6638) | surowy log ramek po TCP (port 6638) |
| `test_link.cpp`, `test_framer.cpp`, `test_start.cpp` | host-side tests against a recorded log | testy na komputerze względem nagranego logu |

## Before you build / Zanim zbudujesz

- **EN.** Rename the zones in `ZONES`. Zone ids (1109, 1114, …) are those of the installation studied; check yours
  in the `LISTWY` records. For Stage B define `TECH_MODULE_ID_TAIL` (the last four characters of your module's ID,
  see the specification, section 4); the default is `"0000"`.
- **PL.** Zmień nazwy stref w `ZONES`. Identyfikatory stref (1109, 1114, …) pochodzą z badanej instalacji; sprawdź
  swoje w rekordach `LISTWY`. Dla Etapu B zdefiniuj `TECH_MODULE_ID_TAIL` (cztery ostatnie znaki identyfikatora
  modułu, patrz specyfikacja, rozdział 4); domyślnie `"0000"`.
- **EN.** The configuration has no API encryption key or OTA password. Add your own before use on a shared network.
  **PL.** Konfiguracja nie ma klucza szyfrowania API ani hasła OTA. Dodaj własne przed użyciem we wspólnej sieci.
- **EN.** Transmit is off by default and must stay off while the original module is connected.
  **PL.** Nadawanie jest domyślnie wyłączone i musi takie pozostać, gdy oryginalny moduł jest podłączony.
