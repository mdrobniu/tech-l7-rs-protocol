# Protokół portu RS sterownika TECH L-7 (moduł internetowy ST-505) — specyfikacja

Stan: 2026-12-23. Sterownik L-7 v3.0.5, moduł ST-505 (płytka ST-509_1_B, „wersja modułu 4.0.3").
Dokument zbiera wyłącznie ustalenia potwierdzone pomiarem na jednej instalacji (odwrotna inżynieria na własnym
urządzeniu, w celu lokalnego odczytu i sterowania). Wersja angielska: [protocol.md](protocol.md).

Oznaczenia pewności: **[P]** potwierdzone na nagraniach (liczba prób w tekście), **[H]** hipoteza, **[?]** nieznane.

Podstawa: ok. 7 godzin nagrań obu linii (422 416 ramek, 0 nierozpoznanych), ok. 510 zmian wysłanych z chmury
emodul.pl w sześciu rundach testów, podsłuch ruchu sieciowego modułu.

---

## 1. Warstwa fizyczna

| Cecha | Wartość | Pewność |
|---|---|---|
| Złącze | RJ12 między listwą L-7 a modułem | [P] |
| Linia B2 | sterownik → moduł, ok. 3,3 V | [P] |
| Linia B3 | moduł → sterownik, ok. 7,5–8,2 V (podciąganie po stronie sterownika) | [P] |
| T1, B1 | +12 V | [P] |
| T2, T3 | ok. 0,8 V powyżej minusa elektrolitu modułu — **nie jest twardą masą modułu** | [P] pomiar, znaczenie [?] |
| Transmisja | 9600 b/s, 8N1, **polaryzacja odwrócona** (spoczynek = stan niski) | [P] |
| Bez sterownika | wszystkie piny modułu 0 V (poziomy pochodzą ze sterownika) | [P] |

Oznaczenia pinów wg rzędów pól lutowniczych gniazda J4 modułu (górny T1–T3, dolny B1–B3).

Zwykły UART bez inwersji nie odczyta tych linii przy żadnej prędkości ani parzystości (sprawdzone: 280 konfiguracji
na każdej linii). To nie jest RS-485 ani protokół SBUS regulatorów pokojowych.

### 1.1. Podłączenie odsłuchu (Etap A, zbudowane)
- B2 → 1 kΩ → GPIO32 (odbiór z inwersją programową).
- B3 → 10 kΩ → węzeł → 5,1 kΩ → masa; węzeł → GPIO33.
- Masa Olimexa: minus kondensatora elektrolitycznego na module (we wtyczce RJ12 nie ma pinu o potencjale masy modułu).
- +12 V z RJ12 nie wolno podłączać do Olimexa.

### 1.2. Znane problemy warstwy fizycznej
- **Okna bez odbioru B3 [P].** Gdy sterownik jest w trybie pracy „komfort" albo ma antystop = 1 (wiele wyjść
  załączonych), Olimex przez 0,5–10 s nie odbiera żadnej ramki modułu, choć moduł nadaje (sterownik potwierdza jego
  bajty). 21 okien w 6 h, powtarzalne w trzech rundach. B2 odbierana bez strat. Pojedyncze ramki B3 giną też
  w chwili, gdy strefa zaczyna grzać (załączenie wyjścia). Przyczyna [H]: spadek poziomu B3
  poniżej progu wejścia ESP32 przez dzielnik ×0,34 albo przesuwanie się potencjału sterownika względem masy
  modułu/Olimexa. Do rozstrzygnięcia pomiarem.
- **Punkt odniesienia w Etapie B [?].** Po wyjęciu modułu znika minus elektrolitu. Nie wiadomo, względem czego
  sterownik nadaje B2 i czyta B3; trzeba znaleźć odniesienie po stronie sterownika.

### 1.3. Odporność parsera (znalezione 2026-12-23)
Parser ramek, który sprawdza tylko CRC całego bufora, gubi synchronizację po jednej uszkodzonej lub uciętej ramce:
kolejne dobre ramki doklejają się do uszkodzonej i CRC nigdy się nie zgadza. Zmierzone na prawdziwym ruchu: średnio
3100 z 6000 ramek utraconych po jednym złym bajcie. Nagłówek `02 26 FF F4` nie występuje wewnątrz poprawnej ramki
(sprawdzone na 100 tys. ramek), więc parser musi zaczynać od niego na nowo; strata spada do 1–2 ramek. „Okna bez
odbioru B3" opisane wyżej to najpewniej ten błąd, a nie długi zanik sygnału (do potwierdzenia).

---

## 2. Ramka

```
02 26 FF F4 | adres 3B | nagłówek | adres2 2B | długość 2B BE | ładunek | dopełnienie zerami | 02 18 | CRC16 2B BE
```

| Pole | Sterownik (B2) | Moduł (B3) |
|---|---|---|
| adres | `04 00 00` | `17 88 00` |
| adres2 | `17 88` | `04 00` |

- `FF F4` — stałe (w starszym protokole TECH: adres modułu Ethernet).
- **CRC16-MCRF4XX**: wartość początkowa 0xFFFF, wielomian odbity 0x8408, bez końcowego XOR; liczone z ramki bez
  `02 18`; zapis big-endian. [P] 422 416 ramek.
- Długość liczy sam ładunek; ładunek dopełniany zerami do wielokrotności 4 bajtów.
- Sekwencja `02 18` może wystąpić w danych — koniec ramki rozpoznaje się po zgodności CRC.

### 2.1. Nagłówek (trzy postaci)
| Nazwa | Bajty | Znaczenie |
|---|---|---|
| zwykły | `06 04 00 00 00 FF FF 00 00` | nic nie potwierdzam |
| potwierdzenie | `06 04 LL LL FF' FF FF 00 00` | `LL LL` = licznik odebranych bajtów (BE), `FF'` = flaga: `01` odebrano część, `03` komplet |
| zgoda | `04 02 01 FF FF` | zgoda na zapowiedzianą wiadomość drugiej strony |

### 2.2. Ładunek (cztery postaci)
| Nazwa | Bajty | Znaczenie |
|---|---|---|
| JAŁOWA | `03 02` | nic do wysłania |
| ZAPOWIEDŹ | `01 01 00 00 00 TT LL LL` | zapowiedź wiadomości typu `TT` o długości `LL LL` (BE) |
| DANE | `03 01` + do 134 bajtów | fragment wiadomości |
| KONIEC | `03 01` (bez danych) | koniec wiadomości |

Typ `49` = tekst ASCII w nawiasach `<...>`, typ `50` = dane binarne.

Przykład ramki jałowej sterownika:
`02 26 FF F4 04 00 00 06 04 00 00 00 FF FF 00 00 17 88 00 02 03 02 00 00 02 18 <CRC>`

---

## 3. Warstwa łącza

- **Sterownik odpytuje, moduł odpowiada.** Sterownik wysyła ramkę co 67 ms (66–68), ok. 15 na sekundę, także gdy
  nie ma nic do przekazania. Po każdej ramce sterownika jest dokładnie jedna ramka modułu. [P]
- Moduł odpowiada 2,8–4,5 ms po końcu ramki sterownika (najwyżej 5,8 ms). [P]
- Nie zmierzono: ile sterownik czeka na odpowiedź i co robi, gdy jej nie ma. [?]

### 3.1. Przebieg wiadomości (identyczny w obu kierunkach)
```
nadawca:  ZAPOWIEDŹ (typ, długość)        odbiorca: nagłówek „zgoda"
nadawca:  DANE (≤134 B)                   odbiorca: potwierdzenie, flaga 01 (część) lub 03 (komplet)
          ... kolejne DANE, aż do kompletu ...
nadawca:  KONIEC                          odbiorca: zwykła ramka
```
- Licznik w potwierdzeniu narasta przez wszystkie fragmenty wiadomości.
- Nadawca wysyła KONIEC dopiero po potwierdzeniu z flagą 03.
- Wiadomości w obu kierunkach mogą się zazębiać: jedna ramka może nieść naraz nagłówek dotyczący wiadomości
  odbieranej (zgoda, potwierdzenie) i ładunek wiadomości nadawanej (ZAPOWIEDŹ, DANE, KONIEC).
- W nagraniach wystąpiło 66 różnych układów wymiany; wszystkie składają się z tych dwóch klocków. [P]

### 3.2. Weryfikacja modelu
Automat modułu (`tools/tech_link_sim.py`, `esphome/tech_link.h`) odtworzył **160 239 z 160 269** odpowiedzi modułu
bajt w bajt na 6-godzinnym nagraniu; 30 różnic leży w oknach utraty odbioru B3 (1.2).

---

## 4. Wiadomości, które moduł wysyła sam z siebie

| Wiadomość | Typ | Treść | Kiedy | Pewność |
|---|---|---|---|---|
| Potwierdzenie | 50 | `03 1E 00 01` | po każdej wiadomości tekstowej sterownika | [P] |
| Identyfikator | 50 | `06 2B 00` + 4 znaki ASCII | co 10 s (9,8–10,2) | [P] |
| Czas | 50 | `0A 16 00` + 4 B LE + `00 00 00 00` | co godzinę | [P] |

- **Identyfikator** to cztery ostatnie znaki identyfikatora modułu (ten sam ciąg jawnym tekstem kończy każdy pakiet
  modułu do chmury). Czy sterownik go sprawdza — [?].
- **Czas** to czas lokalny zapisany jak sekundy epoki (UTC + przesunięcie strefy). Zmiana strefy czasowej w portalu
  nie wpływa na tę ramkę. [P]

### 4.1. Mechanizm krytyczny: potwierdzenie steruje sterownikiem
- Sterownik **nie wysyła następnej wiadomości**, dopóki moduł nie potwierdzi poprzedniej przez `03 1E 00 01`.
  Sprawdzone na wszystkich 1433 wiadomościach tekstowych sterownika: po 1416 następnym zdarzeniem jest
  potwierdzenie; pozostałe 17 przypada na chwile, w których odbiór B3 gubił ramki (1.2), czyli potwierdzenie
  było, ale się nie nagrało. Najmniejszy odstęp między potwierdzeniami: 4,29 s. [P]
- Moduł wysyła potwierdzenie w chwili przekazania wiadomości do chmury (748 z 760 potwierdzeń zbiega się z pakietem
  do chmury, mediana 35 ms) i nie częściej niż co ok. 4,5 s. Skutek: sterownik oddaje najwyżej jedną wiadomość
  na 4,5 s. [P]
- Wiadomości binarnej sterownika (`03 01 00 00`) moduł nie potwierdza. [P] 1 próba
- Zamiennik modułu, który nie wysyła potwierdzeń, dostanie najpewniej jedną wiadomość i nic więcej. [H]
- Nie zmierzono, po jakim czasie sterownik ponawia lub porzuca niepotwierdzoną wiadomość. [?]

### 4.2. Start łączności (nagrany przy restarcie modułu) [P] 1 start
**Sterownik bez modułu** przestaje odpytywać co 67 ms i co **3,0 s** wysyła krótką sondę (13 ramek, odstępy 3001–3009 ms):
`02 26 FF F4 04 00 00 06 17 88 00 02 03 02 00 00` + `02 18` + CRC.

**Powitanie** (odtworzone przez automat bajt w bajt, 54/54 wymian):
1. Moduł: `02 26 FF F4 04 00 00 08 01 01 00 00 00 01 00 01` — zapowiedź wiadomości typu `01` o długości 1, z adresem
   `04 00 00` i bez nagłówka. W nagraniu 291 ms po sondzie.
2. Sterownik: zwykła ramka ze zgodą. Moduł: DANE = jeden bajt `00`. Sterownik: potwierdzenie. Moduł: KONIEC.
3. Moduł: wiadomość binarna (typ 50, 88 bajtów) z **opisem modułu** — lista pól `[długość][znacznik][00][wartość]`.
4. Sterownik po 0,3 s: `<INIT|6|1|>`, a potem sam (bez `<PW>`) pełny zrzut. Pierwsze wiadomości `MI`, `LISTWY`, `SU`
   mają flagę `|1|` zamiast `|0|`.
5. Moduł po ok. 4 s: pole czasu z aktualnym czasem; identyfikator co 10 s od startu.

| Pole opisu | Wartość | Znaczenie |
|---|---|---|
| `04 15 00 03 40` | `03 40` | wersja modułu 4.0.3 (tę pokazuje listwa) |
| `0A 14 00` + 6 B + `00 00` | adres MAC | |
| `06 28 00 06 00 00 00` | 6 | [?] |
| `0A 16 00` + 8 B | czas (przy starcie zera) | to samo pole co godzinna ramka czasu |
| `06 2A 00 F9 01 00 00` | 505 | model ST-505 |
| `03 1E 00 01` | 1 | to samo pole co potwierdzenie |
| `06 2B 00` + 4 znaki | końcówka identyfikatora | to samo co ramka co 10 s |
| `03 01 00 00` | 0 | to samo co binarna wiadomość sterownika z menu „Moduł internetowy" [?] |
| `06 02 00`, `06 03 00`, `06 04 00`, `06 05 00` + 4 B | IP, maska, brama, DNS modułu | |
| `03 0A 00 01` | 1 | [?] |

Wszystkie wiadomości binarne są więc polami tej samej listy; ramki okresowe z rozdziału 4 to pojedyncze pola.
Nie wiadomo, czy powitanie musi przyjść ok. 290 ms po sondzie, ani czy sterownik sprawdza wersję i model. [?]

---

## 5. Wiadomości sterownika (B2)

Wszystkie tekstowe mają postać `<RODZAJ|wersja|flaga|rekord|rekord|...>`, pola rekordu rozdzielone przecinkami.
Temperatury zawsze ×10 (217 = 21,7 °C).

| Wiadomość | Kiedy |
|---|---|
| `<LISTWY|1.0.0|0|...>` | zmiana stanu strefy (krok 0,1 °C), odpowiedź na komendę, zrzut po synchronizacji |
| `<MI|1.0.0|0|...>` | zmiana pozycji menu lub jej dostępności, zrzut |
| `<SU|1.0.0|0|...>` | zmiana stanu wyjścia, zrzut (wersja) |
| `<INIT|6|1|>` | początek zrzutu po `<PW>` |
| binarna `03 01 00 00` | raz, przy wejściu w „Moduł internetowy" w menu listwy; znaczenie [?] |

### 5.1. Rekordy `LISTWY`
| Typ | Budowa | Znaczenie |
|---|---|---|
| 100 | `99,0,100` | korzeń (listwa) |
| 101 | `idStrefy,99,101,nr,TEMP,NASTAWA,STAN,WYŁ,-2,-2,0,1,0` | strefa |
| 102 | `idTrybu,idStrefy,102,tryb,czas,nastawa,indeks` | tryb strefy |
| 103 | `idHarm,idStrefy|99,103,indeks|-2,maska,...` (25 pól) | harmonogram (lokalny: rodzic = strefa, indeks −2; globalny: rodzic 99, indeks 0–4) |
| 105 | `idStrefy+3,idStrefy,105,0,0,1,-1,-2000,-1,-1,0` | obiekt przy strefie, prawdopodobnie dodatkowy czujnik; pola [?] |
| 108 | `98,0,108,1,0,0,N^1004` | tryb pracy sterownika N |
| 200 | `idStrefy+1,idStrefy,200,NAZWA_HEX,ikona` | nazwa strefy (UTF-8 szesnastkowo) i ikona |

**Rekord 101:**
- `TEMP` = −2000 → strefa bez czujnika.
- `NASTAWA` = temperatura obowiązująca w danej chwili (z trybu, harmonogramu albo trybu pracy sterownika).
- `STAN` — maska bitowa: 1 = strefa żąda grzania (przekaźnik), 8 = sterownik w trybie chłodzenia, 16 = grzanie strefy
  wyłączone w menu.
- `WYŁ`: 0 = strefa włączona, −1 = wyłączona, −2 = przejściowo zaraz po włączeniu.

**Rekord 102:** tryb 1 = harmonogram lokalny, 2 = globalny (indeks 0–4), 3 = stała temperatura, 4 = czasowy.
`czas`: przy trybie czasowym pozostałe minuty (maleje co minutę), przy pozostałych 6100 (bez limitu) albo
przejściowo 0 zaraz po komendzie.

### 5.2. Rekordy `MI` (menu)
Budowa: `id,rodzic,typ,dostęp,txtId,?,?,...`. Pole `dostęp` 0/1 mówi, czy pozycja jest aktywna.

| Typ | Rodzaj | Dalsze pola |
|---|---|---|
| 0 | grupa | — |
| 1, 2, 3 | liczba | wartość, min, max, domyślna, jednostka |
| 10 | włącz/wyłącz | wartość, domyślna |
| 11 | wybór z listy | wartość, domyślna, pary (txtId, wartość) |
| 111 | wybór (tryb pracy) | jak 11 |
| 20 | okno dialogowe (akcja) | — nie wywoływać |
| 30 | pozycja 1554, 21 pól | układ [?] |

### 5.3. Rekordy `SU`
| Id | Typ | Przykład | Znaczenie |
|---|---|---|---|
| 1154 | 50 | `1154,0,50,1,3.0.5,873,29,6,"L-7",XXXXXXXX` | wersja i nazwa sterownika; ostatnie pole [?] |
| 1000 | 11 | `1000,0,11,1,S,1736,5` | styk beznapięciowy, S = 0/1 |
| 1002 | 11 | `1002,0,11,1,S,3089,17` | pompa, S = 0/1 |
| 1001 | 1 | `1001,0,1,0,0,795,-2000,-1,-1,1` | czujnik bez odczytu; znaczenie [?] |
| 1003 | 24 | `1003,0,24,0,...,-1,1^30194` | [?] |

---

### 5.4. Pola binarne sterownika i menu „Moduł internetowy” [P] 1 sesja z filmem

Sterownik też wysyła wiadomości binarne (typ `50`) — te same pola `[długość][znacznik][00][wartość]`, którymi moduł opisuje się przy starcie (4.2). Moduł nie potwierdza ich przez `03 1e`.

| Pole (sterownik → moduł) | Kiedy | Reakcja modułu |
|---|---|---|
| `03 01 00 01` | zaznaczenie DHCP w menu sterownika | `06 02 00`+IP, `06 03 00`+maska, `06 04 00`+brama: najpierw same zera, po uzyskaniu adresu właściwe wartości |
| `03 01 00 00` | odznaczenie DHCP | od razu trójka 02/03/04 z aktualnymi adresami |
| `06 02 00`+IP, `06 03 00`+maska, `06 04 00`+brama, `06 05 00`+DNS | zatwierdzenie adresu wpisanego ręcznie (każde pole osobno) | brak odpowiedzi; moduł zmienia swój adres |
| `03 0b 00 01` | „Rejestracja” modułu → TAK | `03 0a 00 00`, a po ok. 0,2 s `03 0a 00 01` + `06 0c 00`+kod (LE32) — liczba pokazywana na ekranie jako kod rejestracyjny; kod pochodzi z chmury |
| `0a 16 00 ff ff ff ff ff ff ff 7f` | włączenie „Automatyczny” w ustawieniach czasu | brak odpowiedzi w ciągu 10 min [H: prośba o czas] |

Wersja modułu, MAC i IP pokazywane w menu sterownika pochodzą z opisu modułu (pola `15`, `14`, `02`). ST-505 podaje w opisie `03 01 00 00` także wtedy, gdy pracuje z DHCP.

### 5.5. Inne urządzenia na tej samej magistrali: bajty 3–4 ramki to adres [P dla zaworu, H dla reszty]

Ramka zaczyna się od `02 26`, a dwa kolejne bajty wybierają urządzenie: `FF F4` — moduł internetowy (cała reszta tego dokumentu), `FF E4` — panel kontrolny, a przy rejestracji zaworu mieszającego o adresie 12345 sterownik wysłał `02 26 30 39 …` (0x3039 = 12345).

**Zimny start sterownika** [P] (wyłączenie i włączenie zasilania, moduł podłączony): po ok. 4 s sterownik wysyła ramkę wykrywania `02 26 ff f4 17 88 00 00`, moduł odpowiada `02 26 ff f4 17 88 00 06` (obie z końcówką `02 18` + CRC). Następnie sterownik sam otwiera łącze — pierwsza zapowiedź idzie bez nagłówka (`… 04 00 00 00 17 88 00 08 …`) — i wysyła wiadomość typu `01` z 512 bajtami zer, potem wiadomość binarną z pytaniem o pola (wpisy bez wartości: `01 02 03 04 05 0a 14 15 1e 2a 28 34 3b 37` oraz prośba o czas). Moduł odpowiada opisem 70 B: pola `15, 14, 28, 2a, 1e, 01, 02, 03, 04, 05, 0a` (bez `16` i `2b`). Dalej sterownik wysyła `<INIT|6|1|>` i bez prośby modułu pełny zrzut (`LISTWY`, `SU`, `MI`), bramkowany potwierdzeniami. Pierwszy zrzut zawiera temperatury stref `-2000` (jeszcze niezmierzone). Ramka szukania panelu ma tę samą budowę z adresem `FF E4`, więc panel najpewniej odpowiada `02 26 ff e4 17 88 00 06` [H].

- **Panel kontrolny włączony** [P]: sterownik co 6,0 s wysyła `02 26 ff e4 17 88 00 00` (8 bajtów + końcówka `02 18` i CRC) i po każdej takiej ramce przez 3,1 s nie odpytuje modułu. Trwa to bez końca, dopóki opcja jest włączona; po ok. 3 minutach sterownik pokazuje alarm „Brak komunikacji — Panel kontrolny”. Wiadomość modułu przerwana taką ciszą jest powtarzana.
- **Rejestracja zaworu** [P] 1 raz: ramka 80 bajtów `02 26 30 39` + lista czwórek `[identyfikator 2 B][00 00]`, potem 9,1 s bez odpytywania modułu i komunikat „Niepowodzenie operacji” (zaworu nie ma).

Zamiennik modułu musi te ramki odrzucać, łapać synchronizację na następnym `02 26 ff f4` i **nie traktować kilkusekundowej ciszy jako utraty łączności** (nie zamawiać pełnego zrzutu `<PW>`).

## 6. Komendy modułu (B3)

### 6.1. Identyfikatory (badana instalacja, 5 stref z czujnikami)
| Strefa | nr | id strefy | id nazwy | id trybu | id harm. lokalnego | menu od |
|---|---|---|---|---|---|---|
| Strefa 1 | 0 | 1109 | 1110 | 1111 | 1113 | 1005 |
| Strefa 2 | 1 | 1114 | 1115 | 1116 | 1118 | 1017 |
| Strefa 3 | 2 | 1119 | 1120 | 1121 | 1123 | 1029 |
| Strefa 4 | 3 | 1124 | 1125 | 1126 | 1128 | 1041 |
| Strefa 5 | 4 | 1129 | 1130 | 1131 | 1133 | 1053 |

Reguła: nazwa = strefa + 1, tryb = strefa + 2, harmonogram lokalny = strefa + 4, kolejna strefa co 5; pozycje menu
strefy co 12. Strefy 6–8 (1134, 1139, 1144) istnieją w sterowniku bez czujników. Harmonogramy globalne 1–5 mają
id 1149–1153 (indeks 0–4).

### 6.2. Lista komend
| Funkcja | Komenda | Odpowiedź sterownika |
|---|---|---|
| Stała temperatura | `<X|1.2.13|idTrybu,3,0,T,0>` | 102, zwykle 101, potem `MI` pozycji „stała temperatura" |
| Tryb czasowy N minut | `<X|1.2.13|idTrybu,4,N,T,0>` | 102 z licznikiem minut |
| Harmonogram lokalny | `<X|1.2.13|idHarm,maska,…20 pól…|idTrybu,1,0,0,0>` | 101, 102, 103, `MI` wyboru harmonogramu |
| Harmonogram globalny k | `<X|1.2.13|1149+k,maska,…|idTrybu,2,0,0,k>` | jak wyżej |
| Strefa wyłącz / włącz | `<X|1.2.13|idStrefy,-1>` / `,-2>` | 101 (pole WYŁ) + `MI` grupy strefy |
| Nazwa i ikona | `<X|1.2.13|idNazwy,HEX,ikona>` | rekord 200 |
| Pozycja menu | `<X|0.0.1|id,wartość>` | `MI` z nową wartością po ok. 0,2 s |
| Pełna synchronizacja | `<PW>` | `<INIT|6|1|>`, potem ok. 25 wiadomości (całe menu, strefy, tryby, harmonogramy, nazwy, wersja) — ok. 2 min |

- Kilka rekordów można połączyć znakiem `|` w jednej komendzie (dwie strefy naraz, jeden harmonogram w dwóch
  strefach). [P]
- Wartości ujemne zapisuje się ze znakiem (`<X|0.0.1|1027,-7>`).
- Sterownik odpowiada po 0,15–0,39 s (mediana 0,19). [P] ok. 480 komend

### 6.3. Harmonogram (22 pola)
`id, maska, obniżona_A, (start, stop, temp)×3, obniżona_B, (start, stop, temp)×3`
- `maska` = dni zestawu A: bit 0 niedziela, bit 1 poniedziałek … bit 6 sobota (62 = pn–pt, 126 = pn–sob,
  127 = wszystkie, 0 = żadne). Zestaw B obowiązuje w pozostałe dni.
- `start`, `stop` — minuty od północy; przedział nieużywany = `6100,6100,200`.
- Harmonogram wykonuje sterownik; po zmianie od razu przelicza obowiązującą nastawę.
- Harmonogram bez przedziałów jest przyjmowany.

### 6.4. Pozycje menu (N = numer strefy 1–5, podstawa = 1005 + 12·(N−1))
| Id | Nazwa | Wartości |
|---|---|---|
| 1004 | Tryb pracy sterownika | 0 normalny, 1 urlopowy, 2 ekonomiczny, 3 komfortowy |
| podstawa + 0 | Pompa podłogowa strefy | 0/1 |
| podstawa + 1 | Grzanie: załączone | 0/1 |
| podstawa + 2 | Grzanie: wybór harmonogramu | −1 lokalny, 0–4 globalny |
| podstawa + 3 | Grzanie: stała temperatura | 50–350 |
| podstawa + 4, 5, 6 | Chłodzenie: załączone, wybór harmonogramu, stała temperatura | jak grzanie; dostępne tylko przy 1107 ≠ 0 |
| podstawa + 7, 8, 9 | Temperatura komfortowa, ekonomiczna, urlopowa | 50–350 |
| podstawa + 10 | Kalibracja czujnika | −100…100 |
| podstawa + 11 | Histereza | 1–50 |
| 1101, 1102 | Opóźnienie: styk beznapięciowy, pompa | 0–600 s |
| 1103 | Antystop pompy (odsłania 1104–1106) | 0/1 |
| 1107 | Grzanie / chłodzenie | 0 grzanie, 1 chłodzenie, 2 automatyczny |
| 1108, 1532, 1540, 1556 | okna dialogowe: ustawienia fabryczne, zawór | **nie wysyłać** (nieodwracalne) |
| 15xx | zawór mieszający | nie testowane (brak zaworu) |

Każda pozycja widoczna w chmurze została co najmniej raz przestawiona i przywrócona.

---

## 7. Zachowania, o których musi wiedzieć zamiennik modułu

1. **Potwierdzenie `03 1E 00 01`** po każdej wiadomości tekstowej — bez niego sterownik milknie (4.1).
2. **Nastawa przy trybie pracy eko / komfort / urlop.** Sterownik zapisuje nastawę, ale rekordy 101 i 102 dalej
   pokazują temperaturę trybu pracy. Jedynym potwierdzeniem zapisu jest `MI` pozycji „stała temperatura". Nastawa
   zaczyna obowiązywać po powrocie do trybu normalnego. [P] 3 próby
3. **Potwierdzenie nastawy.** Rekord 102 przychodzi zawsze; rekord 101 tylko wtedy, gdy coś się w strefie zmieniło
   (przy powtórzeniu tej samej wartości go nie ma).
4. **Tryb czasowy 0 minut** = natychmiastowy powrót do nastawy stałej. Przyjęte: 1, 15, 1440 minut.
5. **Zakresy sprawdza chmura, nie wiemy, czy sterownik.** Żadna wartość spoza zakresu nie trafiła nigdy na RS
   (chmura odrzuca). Zamiennik musi pilnować zakresów z rekordu `MI` (min, max); reakcja sterownika na złą
   wartość [?].
6. **Zmiana trybu pracy** (1004) powoduje zrzut wszystkich ośmiu stref z nową nastawą i rekord 108.
7. **Przełączenie grzanie/chłodzenie** (1107) zmienia dostęp do grup menu stref; przy chłodzeniu bit 8 w `STAN`.
8. **Przypisanie harmonogramu globalnego** przestawia też pozycję menu „wybór harmonogramu" strefy.
9. **Nastawa przy wyłączonej strefie** jest przyjmowana i zapamiętywana.
10. **Zapis tej samej wartości** do menu jest wykonywany i potwierdzany normalnie (brak filtrowania powtórzeń).
11. **Nazwy stref przechowuje sterownik**; dowolne UTF-8, sprawdzone do 36 znaków, znaki `,|<>` bezpieczne.
12. **Zmiana nastawy może przełączyć styk beznapięciowy** — `SU 1000` przychodzi zaraz po rekordzie strefy.
13. **Synchronizacja z chmury** jest dozwolona raz na 15 minut (ograniczenie chmury, nie sterownika).

---

- **Szybkie zmiany się zlewają** [P]: sterownik wysyła jedną wiadomość na ok. 4,5 s i zawsze stan aktualny; z pięciu kolejnych zmian trybu pracy w 10 s wysłane zostały dwie.
- **Praca ręczna nie jest raportowana** [P]: ręczne załączenie zaworów, styku i pompy z menu sterownika nie zmienia żadnego rekordu na RS.
- **Zatwierdzenie bez zmiany też wysyła rekord** [P] (opóźnienia styku i pompy).

- **Tryb pracy `1004`** [P]: 0 normalny, 1 urlopowy, 2 ekonomiczny, 3 komfortowy; **grzanie/chłodzenie `1107`**: 0 grzanie, 1 chłodzenie, 2 automatyczny (w chłodzeniu pole 6 rekordów 101 = 8).
- **Antystop pompy** [P]: włączenie od razu uruchamia pompę i jest to raportowane (`SU 1002`).

## 8. Kanał modułu do chmury (dla porządku — nie do odtworzenia)

- Moduł łączy się z `zaarin.techsterowniki.pl:2000` co 5 s, za każdym razem nowym połączeniem TCP.
- Pakiet: N bloków po 16 bajtów szyfrogramu + 2 bajty + `7E` + 24 znaki jawnego identyfikatora modułu.
- Szyfr blokowy 128-bitowy w trybie ECB (stały pierwszy blok odpowiedzi serwera), zgodny z AES-128; klucz w
  zabezpieczonej pamięci modułu — nieznany.
- Pakiet z chmury = komenda RS + 6 bajtów nagłówka, dopełnione do 16. Każda z 262 komend na B3 była poprzedzona
  pakietem z chmury (mediana 0,07 s). Opóźnienie komendy 0,1–5,2 s wynika z odpytywania co 5 s.
- Pakiet 74 B z chmury co ok. 47 s bez skutku na RS; port 80 (`zdalnie.techsterowniki.pl`) bez związku z RS.
- Lokalna strona WWW modułu służy tylko do konfiguracji sieci i rejestracji.

Wniosek: Olimex nie może udawać modułu wobec chmury. Chmurę da się zachować tylko w układzie pośrednika.

---

## 9. Czego nie wiemy

| Nr | Pytanie | Jak to rozstrzygnąć |
|---|---|---|
| 1 | Początek łączności po włączeniu **sterownika** (start po restarcie modułu jest opisany w 4.2) | testy ręczne S3–S4 |
| 2 | Zachowanie sterownika bez odpowiedzi modułu i bez potwierdzeń (czasy, ponowienia, alarm) | test S2, Etap B |
| 3 | Czy sterownik sprawdza 4-znakowy identyfikator modułu | Etap B (inna wartość / pominięcie) |
| 4 | Reakcja sterownika na wartość spoza zakresu | Etap B (nadawanie z Olimexa) |
| 5 | Punkt odniesienia napięć po wyjęciu modułu; przyczyna okien bez odbioru B3 | pomiary miernikiem |
| 6 | Znaczenie: rekord 105, `MI` typ 30 (1554), `SU` 1001 i 1003, binarna `03 01 00 00`, ostatnie pole `SU 1154` | menu listwy, testy ręczne |
| 7 | Rejestracja modułu, menu „Moduł internetowy" na listwie, alarmy | testy ręczne A1–A5 |
| 8 | Dialogi menu (ustawienia fabryczne, zawór) i zawór mieszający | celowo nie testowane |

---

## 10. Narzędzia i firmware (w tym repozytorium)

| Plik | Do czego |
|---|---|
| `tools/e2e_census.py` | pełny spis ramek, wiadomości, rekordów i sekwencji z logu |
| `tools/e2e_msgs.py` | składanie wiadomości z fragmentów |
| `tools/tech_link_sim.py` | automat łącza modułu, weryfikacja bajt w bajt względem nagrania |
| `tools/e2e_analyze.py`, `tools/tech_rs_local.py` | wczytywanie logów, ramkowanie, CRC |
| `firmware/tech_rs.h` | parser i budowniczowie komend |
| `firmware/tech_link.h`, `firmware/tech_link_task.h` | warstwa łącza i emulacja modułu (Etap B) |
| `firmware/gen_yaml.py` | generator konfiguracji ESPHome: `tech-l7.yaml` (odsłuch, Etap A), `--etap-b` → `tech-l7b.yaml` |

Firmware Etapu B (potwierdzenia, identyfikator, czas z SNTP, `<PW>` po starcie, wznowienie po ciszy sterownika,
tryb debug po USB i po sieci na porcie 6638) kompiluje się, ale **nie był wgrany ani testowany na sprzęcie**.
Surowe nagrania nie są częścią repozytorium (zawierają dane instalacji).
