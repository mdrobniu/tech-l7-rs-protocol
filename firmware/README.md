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

## Zone names and controller fingerprint / Nazwy stref i odcisk sterownika

- **EN.** Entities are named "Strefa 1" … "Strefa 5" (ESPHome cannot rename entities at run time). The real zone name
  is the value of the text field "Strefa N nazwa": it is taken from the controller (record 200) and kept across
  restarts. Typing a new name sends it to the controller; the field changes only when the controller sends the new
  name back. Renaming is allowed only after the zone's name has been received from the controller. Previous
  non-default names are kept in "Strefa N poprzednie nazwy". The controller fingerprint (name + last field of the
  version record) is stored; a different one after reconnecting is reported in "Zmiana sterownika". Whether that field
  is unique per unit is not known.
- **PL.** Encje nazywają się „Strefa 1" … „Strefa 5" (ESPHome nie zmienia nazw encji w czasie pracy). Prawdziwa nazwa
  strefy jest wartością pola „Strefa N nazwa": pochodzi ze sterownika (rekord 200) i jest pamiętana po restarcie.
  Wpisanie nowej nazwy wysyła ją do sterownika; pole zmienia się dopiero, gdy sterownik odeśle nową nazwę. Zmiana jest
  dozwolona dopiero po odebraniu nazwy strefy ze sterownika. Poprzednie niestandardowe nazwy są w „Strefa N poprzednie
  nazwy". Odcisk sterownika (nazwa + ostatnie pole rekordu wersji) jest zapamiętany; inny po ponownym podłączeniu
  pokazuje „Zmiana sterownika". Nie wiadomo, czy to pole jest unikalne dla egzemplarza.

## Network settings from the controller menu (Stage B) / Sieć z menu sterownika (Etap B)

- **EN.** The controller's "Internet module" menu configures the module over RS. The firmware answers like the module and
  reports the board's own Ethernet addresses. With the switch "Siec ustawiana ze sterownika" on (default), ticking DHCP on
  the controller switches the board to DHCP; a manual address is first pinged (not taken if somebody answers), then set,
  then the gateway is pinged — if it does not answer the board returns to DHCP. The setting is stored in flash. Compiled
  and unit-tested against the recording; **not run on hardware**.
- **PL.** Menu „Moduł internetowy" sterownika konfiguruje moduł przez RS. Firmware odpowiada jak moduł i podaje własne
  adresy Ethernetu płytki. Przy włączonym przełączniku „Siec ustawiana ze sterownika" (domyślnie) zaznaczenie DHCP na
  sterowniku przełącza płytkę na DHCP; adres ręczny jest najpierw pingowany (nie jest brany, gdy ktoś odpowiada), potem
  ustawiany, a następnie pingowana jest brama — gdy nie odpowiada, płytka wraca do DHCP. Ustawienie jest pamiętane we
  flash. Skompilowane i sprawdzone testem na nagraniu; **nie uruchamiane na sprzęcie**.

## Local "registration" code (Stage B) / Lokalny kod „rejestracji" (Etap B)

- **EN.** When "Registration" is chosen in the controller's module menu, the real module returns a code obtained from
  the cloud. The firmware answers in the same format with its own random 5-digit code, stored in flash and renewed
  when a different controller is detected (sensor "Kod rejestracji (lokalny)"). It is not a cloud registration.
  Unit-tested for format only; not run on hardware.
- **PL.** Po wybraniu „Rejestracja" w menu modułu na sterowniku prawdziwy moduł zwraca kod pobrany z chmury. Firmware
  odpowiada w tym samym formacie własnym losowym 5-cyfrowym kodem, pamiętanym we flash i losowanym od nowa po wykryciu
  innego sterownika (czujnik „Kod rejestracji (lokalny)"). To nie jest rejestracja w chmurze. Sprawdzony testem
  tylko format; nie uruchamiane na sprzęcie.

## Zone icons / Ikony stref

The icon is the last field of record 200 and of the name command. Numbering taken from the vendor portal.
Firmware: select "Strefa N ikona" (changes only after the controller confirms) and text sensor "Strefa N ikona HA"
with a suggested Home Assistant icon. Compiled, not run on hardware.

| No. | Portal name | EN | PL | Home Assistant |
|---|---|---|---|---|
| 0 | living_room | living room | salon | mdi:sofa |
| 1 | bathroom | bathroom | łazienka | mdi:shower |
| 2 | kitchen | kitchen | kuchnia | mdi:silverware-fork-knife |
| 3 | children | children's room | pokój dziecięcy | mdi:teddy-bear |
| 4 | bedroom | bedroom | sypialnia | mdi:bed |
| 5 | wardrobe | wardrobe | garderoba | mdi:wardrobe |
| 6 | corridor | corridor | korytarz | mdi:coat-rack |
| 7 | garage | garage | garaż | mdi:garage |

## Local zone names / Lokalne nazwy stref

- **EN.** Some controllers do not store zone names (reported for an older L-7E; not captured here). Switch
  "Nazwy stref lokalne" keeps the name and icon in the ESP only, without sending them to the controller. If the
  controller does send a name (record 200), the controller wins. Compiled, not run on hardware.
- **PL.** Niektóre sterowniki nie przechowują nazw stref (zgłoszone dla starszej L-7E; nie nagrywane tutaj).
  Przełącznik „Nazwy stref lokalne" trzyma nazwę i ikonę tylko w ESP, bez wysyłania do sterownika. Jeśli sterownik
  jednak przyśle nazwę (rekord 200), wygrywa sterownik. Skompilowane, nie uruchamiane na sprzęcie.

## Debug output and syslog / Tryb debug i syslog

- **EN.** Two independent switches: "Tryb debug - surowe ramki w logu" (every frame, Stage B) and
  "Tryb debug - dekodowanie w logu" (each message explained: zones, outputs, menu items, module fields). Output goes
  to the ESPHome log: the device web page, the network log and, in Stage B, USB at 460800 baud. Switch "Syslog"
  (off by default) additionally sends every log line as plain UDP syslog to "Syslog serwer (adres IP)" and
  "Syslog port" (default 514). Compiled; decoding unit-tested natively; syslog not run on hardware.
- **PL.** Dwa niezależne przełączniki: „Tryb debug - surowe ramki w logu" (każda ramka, Etap B) i „Tryb debug -
  dekodowanie w logu" (każda wiadomość opisana: strefy, wyjścia, pozycje menu, pola modułu). Wynik trafia do logu
  ESPHome: strona www urządzenia, log sieciowy, a w Etapie B także USB 460800. Przełącznik „Syslog" (domyślnie
  wyłączony) wysyła dodatkowo każdą linię logu zwykłym syslogiem UDP na „Syslog serwer (adres IP)" i „Syslog port"
  (domyślnie 514). Skompilowane; dekodowanie sprawdzone testem natywnym; syslog nie uruchamiany na sprzęcie.
