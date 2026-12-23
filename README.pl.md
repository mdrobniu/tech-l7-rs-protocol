# Sterownik TECH L-7: protokół portu RS i lokalny interfejs na ESPHome

[English](README.md) | **Polski**

Protokół portu RS (RJ12) łączącego sterownik ogrzewania podłogowego TECH Sterowniki **L-7** z modułem internetowym
**ST-505**, odtworzony metodą inżynierii wstecznej, oraz sprzęt i firmware ESPHome dla płytki
**Olimex ESP32-POE-ISO**, która odczytuje temperatury stref lokalnie, bez chmury producenta.

## Zastrzeżenia

- To **niezależny projekt inżynierii wstecznej** (reverse engineering). Nie jest powiązany z firmami TECH Sterowniki
  ani Olimex, nie jest przez nie wspierany ani zatwierdzony. Nazwy i znaki towarowe należą do ich właścicieli.
- Wszystko ustalono, obserwując własne urządzenie autora. Opis może być niepełny lub błędny i może nie pasować do
  innych wersji sprzętu i oprogramowania.
- **Brak jakiejkolwiek gwarancji.** Całość jest udostępniona w stanie „tak jak jest".
- **Autor nie odpowiada** za żadne szkody: uszkodzenie sterownika, modułu lub płytki, niedziałające ogrzewanie,
  wychłodzenie lub przegrzanie pomieszczeń, utratę gwarancji ani żadne inne straty. Podłączasz cokolwiek do
  sterownika ogrzewania wyłącznie na własne ryzyko.
- W gnieździe RJ12 jest +12 V. Błąd w połączeniach może zniszczyć płytkę ESP32 albo sterownik.

## Stan

| Część | Stan |
|---|---|
| Specyfikacja protokołu | kompletna dla normalnej pracy; otwarte pytania w rozdziale 9 |
| Etap A — odsłuch równolegle z oryginalnym modułem (tylko odczyt) | zbudowany i działa |
| Etap B — płytka zamiast modułu (odczyt i zapis) | firmware się kompiluje; **nigdy nie wgrany ani nie testowany na sprzęcie** |
| Etap C — płytka między sterownikiem a modułem (chmura zostaje) | tylko pomysł |

## Zawartość

| Ścieżka | Co |
|---|---|
| [docs/protokol.pl.md](docs/protokol.pl.md) | specyfikacja protokołu (po polsku) |
| [docs/protocol.md](docs/protocol.md) | specyfikacja protokołu (po angielsku) |
| [hardware/](hardware/) | połączenia, części i schematy dla Olimex ESP32-POE-ISO |
| [firmware/](firmware/) | generator konfiguracji ESPHome i źródła C++ |
| [tools/](tools/) | narzędzia w Pythonie do analizy nagranego ruchu |

## W skrócie

- 9600 b/s, 8N1, odwrócona polaryzacja; dwie linie jednokierunkowe (sterownik → moduł ok. 3,3 V, moduł → sterownik ok. 8 V).
- Binarny transport ramkowy z CRC16-MCRF4XX, a w nim wiadomości ASCII, np.
  `<LISTWY|1.0.0|0|1109,99,101,0,217,220,1,0,...>` (strefa, temperatura ×10, nastawa ×10, stan).
- Sterownik odpytuje ok. 15 razy na sekundę; moduł musi odpowiedzieć w kilka milisekund.
- Sterownik wysyła następną wiadomość dopiero po potwierdzeniu poprzedniej przez moduł.

Nazwy stref w repozytorium są zastępcze („Strefa 1" … „Strefa 5").

## Licencja

MIT — patrz [LICENSE](LICENSE).
