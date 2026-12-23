#!/usr/bin/env python3
# Generator tech-l7.yaml (5 stref x te same encje). Uzycie: python3 gen_yaml.py > tech-l7.yaml
# (id encji, nazwa encji, id strefy w sterowniku). Nazwy encji sa stale ("Strefa N"); prawdziwa nazwe strefy firmware pobiera
# ze sterownika (rekord 200) i pokazuje w polu tekstowym "Strefa N nazwa" - wpisanie tam nowej nazwy zapisuje ja w sterowniku.
ZONES=[('strefa1','Strefa 1',1109),('strefa2','Strefa 2',1114),('strefa3','Strefa 3',1119),('strefa4','Strefa 4',1124),('strefa5','Strefa 5',1129)]
# id trybu = strefa+2, id harmonogramu lokalnego = strefa+4, pozycje menu strefy n (0..4) od 1005+12n
GLOBAL_SCHED=[1149,1150,1151,1152,1153]
o=[]; a=o.append
K=None
MAX_TRY=6
def confirm(k, val):
    # kod C++: nastawa potwierdzona wartoscia `val` (z rekordu 101, 102 albo pozycji menu "stala temperatura").
    # Gdy obowiazuje inny tryb pracy sterownika (eko/komfort/urlop), rekord 101 pokazuje temperature trybu, a nie zapisana nastawe.
    return (f'{{ char b[96]; float eff = id({k}_set).state; '
            f'if (!std::isnan(eff) && fabsf(eff - ({val})) > 0.05f) snprintf(b, sizeof(b), "Zapisana %.1f, obowiazuje %.1f (tryb pracy sterownika)", (float) ({val}), eff); '
            f'else snprintf(b, sizeof(b), "Potwierdzona %.1f", (float) ({val})); id({k}_status).publish_state(b); '
            f'id({k}_pend) = NAN; id({k}_oczekuje).publish_state(false); id({k}_blad).publish_state(false); id({k}_zadaj).publish_state({val}); }}')
def retry(k):
    # kod C++: ponow komende albo zglos brak potwierdzenia po MAX_TRY probach
    return (f'if (id({k}_try) < {MAX_TRY}) {{ id({k}_try)++; id({k}_pend_ms) = millis(); '
            f'char b[72]; snprintf(b, sizeof(b), "Ponawiam %.1f (proba %d z {MAX_TRY})", id({k}_pend), id({k}_try)); id({k}_status).publish_state(b); '
            f'id(wyslij_tekst).execute(id({k}_cmd)); }} else {{ '
            f'char b[96]; if (std::isnan(id({k}_set).state)) snprintf(b, sizeof(b), "BLAD: sterownik nie przyjal %.1f ({MAX_TRY} prob)", id({k}_pend)); '
            f'else snprintf(b, sizeof(b), "BLAD: sterownik nie przyjal %.1f ({MAX_TRY} prob), zostaje %.1f", id({k}_pend), id({k}_set).state); id({k}_status).publish_state(b); '
            f'id({k}_blad).publish_state(true); ESP_LOGE("tech", "{k}: %s", b); '
            f'id({k}_pend) = NAN; id({k}_oczekuje).publish_state(false); '
            f'if (!std::isnan(id({k}_set).state)) id({k}_zadaj).publish_state(id({k}_set).state); }}')
def mark(var):
    # kod C++: zapamietaj wyslana nastawe i pokaz "czekam na potwierdzenie"
    return (f'if (!id(tx_enable).state) {{ id({K}_status).publish_state("Nadawanie wylaczone - nie wyslano"); }} else {{ '
            f'id({K}_pend) = {var}; id({K}_pend_ms) = millis(); id({K}_try) = 1; id({K}_cmd) = cmd; id({K}_oczekuje).publish_state(true); id({K}_blad).publish_state(false); '
            f'char b[64]; snprintf(b, sizeof(b), "Wyslano %.1f - czekam na potwierdzenie", (float) ({var})); id({K}_status).publish_state(b); }}')
a('''# TECH L-7 - lokalny odczyt i sterowanie przez port RS (RJ12), plytka Olimex ESP32-POE-ISO (WROOM).
# PLIK GENEROWANY: python3 gen_yaml.py > tech-l7.yaml
# ODCZYT (B2): dziala rownolegle z modulem ST-509 albo bez niego (bez modulu: rezystor 10k z B2 do +3,3 V).
# NADAWANIE (B3): GPIO4 -> 10k -> baza NPN, emiter GND, kolektor B3. Domyslnie WYLACZONE (przelacznik "Nadawanie wlaczone").
#   Ramki zgodne bajt w bajt z przechwyconymi z modulu, ale NADAWANIE Z ESP NIE BYLO JESZCZE TESTOWANE NA SPRZECIE.
#   Uzywac po odlaczeniu modulu ST-509 - dwa nadajniki na B3 beda sie zderzac.
# Pola nastaw/menu pokazuja ostatnia wyslana wartosc; sterownik odsyla stan na B2 tylko przy zmianach.
# Podlaczenie: B2 --[1k..47k]--> GPIO32 ; B3 --[100k]--+--> GPIO33, +--[68k]--> GND ; masa RJ12 -> GND. +12 V nie podlaczac.
# Schemat: docs/olimex_L7_polaczenie.md (Dodatek 4). Protokol: docs/RS_protocol_notes.md (sekcja 21).
substitutions:
  name: tech-l7

esphome:
  name: ${name}
  friendly_name: TECH L-7
  includes:
    - tech_debug.h
    - tech_rs.h

esp32:
  board: esp32-poe-iso
  framework:
    type: arduino

# Ethernet Olimex ESP32-POE-ISO (modul WROOM). Dla wariantu WROVER: clk_mode: GPIO0_OUT
ethernet:
  type: LAN8720
  mdc_pin: GPIO23
  mdio_pin: GPIO18
  clk_mode: GPIO17_OUT
  phy_addr: 0
  power_pin: GPIO12

logger:
  level: DEBUG
  baud_rate: 0   # log tylko przez siec; zwalnia UART0 (potrzebne sa 3 porty)
  # kazda linia logu idzie dodatkowo na syslog UDP, jesli jest wlaczony (przelacznik "Syslog")
  on_message:
    level: DEBUG
    then:
      - lambda: 'techdbg::syslog().send(level, tag, message);'

ota:
  - platform: esphome

web_server:
  port: 80

api:
  actions:
    # Harmonogram + przelaczenie strefy na ten harmonogram.
    #   strefa 1..5; typ 1 = lokalny, 2 = globalny; numer = nr harm. globalnego 1..5 (dla lokalnego bez znaczenia)
    #   dni = maska dni zestawu A: nd 1, pn 2, wt 4, sr 8, czw 16, pt 32, sob 64 (pn-pt = 62); zestaw B = pozostale dni
    #   przedzialy: "05:00-10:00=24.0;11:00-23:00=24.0" (najwyzej 3, co 15 minut); obnizona = temperatura poza przedzialami
    - action: harmonogram
      variables:
        strefa: int
        typ: int
        numer: int
        dni: int
        obnizona_a: float
        przedzialy_a: string
        obnizona_b: float
        przedzialy_b: string
      then:
        - lambda: |-
            static const int ZONE[5] = {%s};
            static const int GLOB[5] = {%s};
            if (strefa < 1 || strefa > 5 || (typ != 1 && typ != 2) || (typ == 2 && (numer < 1 || numer > 5))) {
              ESP_LOGW("tech", "harmonogram: zle parametry"); return;
            }
            int z = ZONE[strefa - 1];
            int sched = typ == 1 ? z + 4 : GLOB[numer - 1];
            id(wyslij_tekst).execute(techrs::schedule_text(sched, dni, obnizona_a, przedzialy_a, obnizona_b, przedzialy_b,
                                                           z + 2, typ, typ == 2 ? numer - 1 : 0));
    # Nazwa i ikona strefy zapisywane w sterowniku (strefa 1..5; nazwa UTF-8; ikona 0..n jak w emodul)
    - action: nazwa_strefy
      variables:
        strefa: int
        nazwa: string
        ikona: int
      then:
        - lambda: |-
            static const int ZONE[5] = {%s};
            if (strefa < 1 || strefa > 5 || nazwa.empty() || nazwa.size() > 40) { ESP_LOGW("tech", "nazwa_strefy: zle parametry"); return; }
            id(wyslij_tekst).execute(techrs::zone_name_text(ZONE[strefa - 1], nazwa, ikona));
    # Dowolna pozycja menu instalatora (wartosc calkowita, temperatury x10)
    - action: menu
      variables:
        pozycja: int
        wartosc: int
      then:
        - script.execute:
            id: wyslij_tekst
            text: !lambda 'return techrs::menu_text(pozycja, wartosc);'
    # Dowolny tekst komendy, np. "<PW>"
    - action: komenda
      variables:
        tekst: string
      then:
        - script.execute:
            id: wyslij_tekst
            text: !lambda 'return tekst;'

uart:
  # B2: sterownik L-7 -> modul. 9600 8N1, polaryzacja odwrocona.
  - id: uart_b2
    rx_pin:
      number: GPIO32
      inverted: true
    baud_rate: 9600
    rx_buffer_size: 2048

  # Nadajnik na B3 (osobny UART, bo ESP32/Arduino nie pozwala na rozna inwersje RX i TX w jednym porcie).
  # Bez inwersji programowej: sygnal odwraca tranzystor NPN.
  - id: uart_tx
    tx_pin: GPIO4
    baud_rate: 9600

  # B3: modul -> sterownik, 9600 8N1, polaryzacja odwrocona. Tylko podglad (zrzut do logu).
  - id: uart_b3
    rx_pin:
      number: GPIO33
      inverted: true
    baud_rate: 9600
    rx_buffer_size: 1024
    debug:
      direction: RX
      dummy_receiver: true
      after:
        timeout: 30ms
      sequence:
        - lambda: UARTDebug::log_hex(direction, bytes, ' ');
''' % (', '.join(str(z[2]) for z in ZONES), ', '.join(map(str,GLOBAL_SCHED)), ', '.join(str(z[2]) for z in ZONES)))

a('sensor:')
for k,n,z in ZONES:
    a(f'''  - platform: template
    id: {k}_cur
    name: "{n} temperatura"
    unit_of_measurement: "°C"
    device_class: temperature
    state_class: measurement
    accuracy_decimals: 1
  - platform: template
    id: {k}_set
    name: "{n} nastawa"
    unit_of_measurement: "°C"
    device_class: temperature
    accuracy_decimals: 1''')
a('''  - platform: template
    id: rs_frames
    name: "RS ramki poprawne"
    state_class: total_increasing
    accuracy_decimals: 0
    entity_category: diagnostic
''')

def menu_number(idn,name,item,lo,hi,step,unit,scale):
    u=f'\n    unit_of_measurement: "{unit}"' if unit else ''
    return f'''  - platform: template
    id: {idn}
    name: "{name}"{u}
    min_value: {lo}
    max_value: {hi}
    step: {step}
    mode: box
    optimistic: true
    entity_category: config
    set_action:
      - script.execute:
          id: wyslij_tekst
          text: !lambda 'return techrs::menu_text({item}, (int) lroundf(x * {scale}));\''''
a('number:')
a('''  - platform: template
    id: syslog_port
    name: "Syslog port"
    icon: mdi:numeric
    min_value: 1
    max_value: 65535
    step: 1
    mode: box
    initial_value: 514
    restore_value: true
    optimistic: true
    entity_category: config''')
MENU_NUM=[]   # (id pozycji, id encji, skala)
for i,(k,n,z) in enumerate(ZONES):
    base=1005+12*i
    K=k
    a(f'''  # ---- {n} (strefa {z}, tryb {z+2}, harmonogram lokalny {z+4}, menu od {base}) ----
  - platform: template
    id: {k}_zadaj
    name: "{n} zadaj nastawe"
    unit_of_measurement: "°C"
    device_class: temperature
    min_value: 5
    max_value: 35
    step: 0.1
    mode: box
    set_action:
      - lambda: |-
          std::string cmd = techrs::mode_text({z+2}, 3, 0, x, 0);
          {mark('x')}
          id(wyslij_tekst).execute(cmd);
  - platform: template
    id: {k}_czas
    name: "{n} czas ograniczenia"
    unit_of_measurement: "min"
    min_value: 1
    max_value: 1440
    step: 1
    mode: box
    optimistic: true
    restore_value: true
    initial_value: 60
    entity_category: config''')
    for suf,nm,off,lo,hi,step,unit in (('komfort','temp. komfortowa',7,5,35,0.1,'°C'),('eko','temp. ekonomiczna',8,5,35,0.1,'°C'),('urlop','temp. urlopowa',9,5,35,0.1,'°C'),
                                       ('kalibracja','kalibracja czujnika',10,-10,10,0.1,'°C'),('histereza','histereza',11,0.1,5,0.1,'°C')):
        a(menu_number(f'{k}_{suf}',f'{n} {nm}',base+off,lo,hi,step,unit,10)); MENU_NUM.append((base+off,f'{k}_{suf}',10))
a('  # ---- wspolne ----')
for idn,nm,item in (('opozn_styk','Opoznienie styku beznapieciowego',1101),('opozn_pompa','Opoznienie pompy',1102)):
    a(menu_number(idn,nm,item,0,600,1,'s',1)); MENU_NUM.append((item,idn,1))
a('')

a('select:')
for k,n,z in ZONES:
    a(f'''  # Ikona strefy w sterowniku (ta sama, ktora pokazuje aplikacja eModul). Zmiana dopiero po potwierdzeniu przez sterownik.
  - platform: template
    id: {k}_ikona_sel
    name: "{n} ikona"
    icon: mdi:image-edit
    optimistic: false
    options: ["0 Salon", "1 Lazienka", "2 Kuchnia", "3 Pokoj dzieciecy", "4 Sypialnia", "5 Garderoba", "6 Korytarz", "7 Garaz"]
    set_action:
      - lambda: |-
          int i = x.empty() ? -1 : (x[0] - '0');
          if (i < 0 || i > 7) return;
          if (id(nazwy_lokalne).state && !id({k}_nazwa_ok)) {{ id({k}_ikona) = i; id({k}_ikona_sel).publish_state(x); id({k}_ikona_ha).publish_state(techrs::icon_mdi(i)); return; }}
          if (!id({k}_nazwa_ok)) {{ ESP_LOGW("tech", "{n}: ikona nie odebrana jeszcze ze sterownika"); return; }}
          if (i == id({k}_ikona)) return;
          id(wyslij_tekst).execute(techrs::zone_name_text({z}, id({k}_nazwa).state, i));''')
OPTS=['Stala temperatura','Ograniczenie czasowe','Harmonogram lokalny']+[f'Harmonogram globalny {i}' for i in range(1,6)]
for k,n,z in ZONES:
    K=k
    a(f'''  # Przelaczenie na harmonogram wysyla sam rekord trybu (bez tabeli przedzialow) - NIE sprawdzone, czy sterownik to przyjmie;
  # pewna droga to akcja "harmonogram", ktora wysyla tabele i tryb razem (tak robi modul).
  - platform: template
    id: {k}_tryb_wybor
    name: "{n} tryb"
    optimistic: true
    options:''')
    for op in OPTS: a(f'      - "{op}"')
    a(f'''    set_action:
      - lambda: |-
          float t = id({k}_zadaj).state;
          if (std::isnan(t)) t = id({k}_set).state;
          std::string cmd;
          if (x == "Stala temperatura" || x == "Ograniczenie czasowe") {{
            if (std::isnan(t)) {{ ESP_LOGW("tech", "brak znanej nastawy - najpierw ustaw temperature"); return; }}
            cmd = x == "Stala temperatura" ? techrs::mode_text({z+2}, 3, 0, t, 0)
                                           : techrs::mode_text({z+2}, 4, (int) id({k}_czas).state, t, 0);
            {mark('t')}
          }} else if (x == "Harmonogram lokalny") {{
            cmd = techrs::mode_text({z+2}, 1, 0, 0, 0);
          }} else {{
            cmd = techrs::mode_text({z+2}, 2, 0, 0, x.back() - '1');
          }}
          id(wyslij_tekst).execute(cmd);''')
for idn,nm,item,opts in (('tryb_pracy','Tryb pracy sterownika',1004,['Normalny','Urlopowy','Ekonomiczny','Komfortowy']),
                         ('grzanie_chlodzenie','Grzanie - chlodzenie',1107,['Grzanie','Chlodzenie','Automatyczny'])):
    a(f'''  - platform: template
    id: {idn}
    name: "{nm}"
    optimistic: true
    entity_category: config
    options:''')
    for op in opts: a(f'      - "{op}"')
    a(f'''    set_action:
      - lambda: |-
          auto idx = id({idn}).index_of(x);
          if (idx.has_value()) id(wyslij_tekst).execute(techrs::menu_text({item}, (int) idx.value()));''')
a('')

a('''switch:
  - platform: template
    id: tx_enable
    name: "Nadawanie wlaczone"
    optimistic: true
    restore_mode: ALWAYS_OFF
    entity_category: config
  # Dla sterownikow, ktore nie przechowuja nazw stref (np. starsze L-7E): nazwa i ikona zapisywane tylko w Olimexie,
  # bez wysylania do sterownika. Jesli sterownik jednak przysle nazwe (rekord 200), wygrywa sterownik.
  # DEBUG: opis kazdej wiadomosci "po ludzku" w logu (strona www urzadzenia, log sieciowy, a w Etapie B takze USB).
  - platform: template
    id: dbg_dekod
    name: "Tryb debug - dekodowanie w logu"
    icon: mdi:text-search
    optimistic: true
    restore_mode: RESTORE_DEFAULT_OFF
    entity_category: config
  # Syslog UDP (zwykly tekst). Domyslnie wylaczony; adres IP serwera i port w encjach ponizej.
  - platform: template
    id: syslog_wl
    name: "Syslog"
    icon: mdi:server-network
    optimistic: true
    restore_mode: RESTORE_DEFAULT_OFF
    entity_category: config
  - platform: template
    id: nazwy_lokalne
    name: "Nazwy stref lokalne"
    icon: mdi:rename-box
    optimistic: true
    restore_mode: RESTORE_DEFAULT_OFF
    entity_category: config''')
for k,n,z in ZONES:
    a(f'''  - platform: template
    id: {k}_wlaczona
    name: "{n} strefa wlaczona"
    optimistic: true
    turn_on_action:
      - script.execute:
          id: wyslij_tekst
          text: !lambda 'return techrs::zone_onoff_text({z}, true);'
    turn_off_action:
      - script.execute:
          id: wyslij_tekst
          text: !lambda 'return techrs::zone_onoff_text({z}, false);\'''')
a('''  - platform: template
    id: antystop
    name: "Antystop pompy"
    optimistic: true
    entity_category: config
    turn_on_action:
      - script.execute:
          id: wyslij_tekst
          text: !lambda 'return techrs::menu_text(1103, 1);'
    turn_off_action:
      - script.execute:
          id: wyslij_tekst
          text: !lambda 'return techrs::menu_text(1103, 0);'

button:
  # Sterownik odsyla komplet danych na B2 (tak robi "wymuszenie synchronizacji" w portalu)
  - platform: template
    name: "Synchronizacja danych"
    entity_category: config
    on_press:
      - script.execute:
          id: wyslij_tekst
          text: "<PW>"

script:
  # Kazda komenda = ramka zapowiedzi + ramka z tekstem (jak modul ST-509)
  - id: wyslij_tekst
    mode: queued
    max_runs: 10
    parameters:
      text: string
    then:
      - if:
          condition:
            # Przez pierwsze 20 s po starcie nic nie wysylamy: ESPHome przy starcie "przywraca" przelaczniki i wywoluje ich akcje
            # (np. strefa wylaczona) - bez tej blokady restart Olimexa wylaczalby strefy w sterowniku.
            lambda: 'return !id(tx_enable).state || millis() < 20000;'
          then:
            - lambda: 'ESP_LOGW("tech", "%s - pominieto: %s", id(tx_enable).state ? "Start urzadzenia (20 s)" : "Nadawanie wylaczone", text.c_str());'
          else:
            - lambda: |-
                ESP_LOGI("tech", "TX: %s", text.c_str());
                auto f = techrs::announce_frame(text);
                id(uart_tx).write_array(f.data(), f.size());
            - delay: 100ms
            - lambda: |-
                auto f = techrs::text_frame(text);
                id(uart_tx).write_array(f.data(), f.size());
            - delay: 400ms

text_sensor:''')
for k,n,z in ZONES:
    a(f'''  - platform: template
    id: {k}_ikona_ha
    name: "{n} ikona HA"
    icon: mdi:home-assistant
    entity_category: diagnostic''')
a('''  - platform: template
    id: rs_last_text
    name: "RS ostatni rekord"
    entity_category: diagnostic''')
for k,n,z in ZONES:
    a(f'''  - platform: template
    id: {k}_tryb
    name: "{n} tryb odczytany"
  # "Wyslano 17.1 - czekam na potwierdzenie" -> "Potwierdzona 17.1" (sterownik odeslal te nastawe na B2) albo "Brak potwierdzenia"
  - platform: template
    id: {k}_status
    name: "{n} status nastawy"
    icon: mdi:check-network-outline
  # poprzednie (niestandardowe) nazwy strefy, najnowsza pierwsza; zapamietane w pamieci flash
  - platform: template
    id: {k}_hist_ts
    name: "{n} poprzednie nazwy"
    icon: mdi:history
    entity_category: diagnostic
    update_interval: 300s
    lambda: 'return id({k}_hist);'
''')
a('''  - platform: template
    id: ster_wersja
    name: "Wersja sterownika"
    entity_category: diagnostic
  # Odcisk sterownika = nazwa + ostatnie pole rekordu wersji (stale dla danej listwy; czy unikalne dla egzemplarza - nie wiadomo).
  # Zapamietany w pamieci flash; gdy po podlaczeniu przyjdzie inny, "Zmiana sterownika" pokazuje poprzedni odcisk.
  - platform: template
    id: ster_odcisk_ts
    name: "Sterownik odcisk"
    icon: mdi:fingerprint
    entity_category: diagnostic
    update_interval: 300s
    lambda: 'return id(ster_odcisk);'
  - platform: template
    id: ster_zmiana
    name: "Zmiana sterownika"
    icon: mdi:swap-horizontal
    entity_category: diagnostic
  - platform: template
    id: ster_tryb_pracy
    name: "Tryb pracy sterownika"''')
a('''
binary_sensor:
  - platform: template
    id: rs_link
    name: "RS lacznosc ze sterownikiem"
    device_class: connectivity''')
for k,n,z in ZONES:
    a(f'''  # wlaczony (podswietlony w Home Assistant) = nastawa wyslana, sterownik jeszcze jej nie potwierdzil
  - platform: template
    id: {k}_oczekuje
    name: "{n} nastawa czeka na potwierdzenie"
    icon: mdi:timer-sand
  # wlaczony = sterownik nie potwierdzil nastawy mimo wszystkich prob (w Home Assistant: "Problem", czerwony)
  - platform: template
    id: {k}_blad
    name: "{n} blad nastawy"
    device_class: problem
  # strefa zada grzania (to samo co "przekaznik" w chmurze)
  - platform: template
    id: {k}_grzeje
    name: "{n} grzeje"
    device_class: heat
  - platform: template
    id: {k}_grzanie_wyl
    name: "{n} grzanie wylaczone w menu"
    entity_category: diagnostic
  - platform: template
    id: {k}_brak_czujnika
    name: "{n} brak czujnika"
    device_class: problem
    entity_category: diagnostic''')
a('''  - platform: template
    id: tryb_chlodzenia
    name: "Sterownik w trybie chlodzenia"
  - platform: template
    id: wyj_styk
    name: "Styk beznapieciowy"
    device_class: running
  - platform: template
    id: wyj_pompa
    name: "Pompa"
    device_class: running''')
a('''
# Nazwy stref: wartosc przychodzi ze sterownika (rekord 200, po synchronizacji albo zmianie nazwy). Wpisanie nowej nazwy
# wysyla ja do sterownika (wymaga wlaczonego nadawania); pole zmienia sie dopiero, gdy sterownik odesle nowa nazwe.
text:
  - platform: template
    id: syslog_serwer
    name: "Syslog serwer (adres IP)"
    icon: mdi:ip-network
    mode: text
    max_length: 15
    initial_value: ""
    restore_value: true
    optimistic: true
    entity_category: config''')
for k,n,z in ZONES:
    a(f'''  - platform: template
    id: {k}_nazwa
    name: "{n} nazwa"
    icon: mdi:rename
    mode: text
    min_length: 1
    max_length: 36
    initial_value: "{n}"
    restore_value: true
    optimistic: false
    set_action:
      - lambda: |-
          // zmiana dozwolona dopiero, gdy nazwa tej strefy zostala odebrana ze sterownika (znamy stan wyjsciowy i ikone)
          if (id(nazwy_lokalne).state && !id({k}_nazwa_ok)) {{
            std::string old = id({k}_nazwa).state;
            if (x != old) {{ if (!old.empty() && old != "{n}") {{ std::string h = old + (id({k}_hist).empty() ? "" : " | " + id({k}_hist)); if (h.size() > 110) h.resize(110); id({k}_hist) = h; id({k}_hist_ts).publish_state(h); }} id({k}_nazwa).publish_state(x); }}
            return;
          }}
          if (!id({k}_nazwa_ok)) {{ ESP_LOGW("tech", "{n}: nazwa nie odebrana jeszcze ze sterownika - najpierw synchronizacja"); return; }}
          if (x == id({k}_nazwa).state) return;
          ESP_LOGI("tech", "{n}: zmiana nazwy '%s' -> '%s', czekam na potwierdzenie sterownika", id({k}_nazwa).state.c_str(), x.c_str());
          id(wyslij_tekst).execute(techrs::zone_name_text({z}, x, id({k}_ikona)));''')
a('''
globals:
  - id: ster_odcisk
    type: std::string
    restore_value: yes
    max_restore_data_length: 40
    initial_value: '""'
'''+''.join(f'''  - id: {k}_ikona
    type: int
    restore_value: yes
    initial_value: '0'
  - id: {k}_nazwa_ok
    type: bool
    restore_value: no
    initial_value: 'false'
  - id: {k}_hist
    type: std::string
    restore_value: yes
    max_restore_data_length: 120
    initial_value: '""'
''' for k,n,z in ZONES)+'''
  - id: last_frame_ms
    type: uint32_t
    restore_value: no
    initial_value: '0'
''')
for k,n,z in ZONES:
    a(f'''  - id: {k}_pend
    type: float
    restore_value: no
    initial_value: 'NAN'
  - id: {k}_pend_ms
    type: uint32_t
    restore_value: no
    initial_value: '0'
  - id: {k}_try
    type: int
    restore_value: no
    initial_value: '0'
  - id: {k}_cmd
    type: std::string
    restore_value: no
''')
a('''

interval:
  # odbior i dekodowanie ramek z B2
  - interval: 20ms
    then:
      - lambda: |-
          uint8_t b;
          auto &p = techrs::parser();
          while (id(uart_b2).available()) {
            if (!id(uart_b2).read_byte(&b)) break;
            if (!p.feed(b)) continue;
            id(last_frame_ms) = millis();
            std::string t = p.text();
            if (t.empty()) continue;
            ESP_LOGD("tech", "tekst: %s", t.c_str());
            id(rs_last_text).publish_state(t.substr(0, 250));
            if (id(dbg_dekod).state) for (auto &l : techdbg::explain_text(t)) ESP_LOGI("dek", "%s", l.c_str());
            for (auto &z : techrs::parse_listwy(t)) {
              switch (z.id) {''')
for k,n,z in ZONES:
    a(f'''                case {z}:
                  id({k}_cur).publish_state(z.has_sensor ? z.cur : NAN); id({k}_set).publish_state(z.set);
                  id({k}_grzeje).publish_state(z.flags & 1); id({k}_grzanie_wyl).publish_state(z.flags & 16);
                  id({k}_brak_czujnika).publish_state(!z.has_sensor); id({k}_wlaczona).publish_state(!z.off);
                  id(tryb_chlodzenia).publish_state(z.flags & 8);
                  if (std::isnan(id({k}_pend))) {{ id({k}_zadaj).publish_state(z.set); }}
                  else if (fabsf(z.set - id({k}_pend)) < 0.05f) {confirm(k,'z.set')}
                  else if (millis() - id({k}_pend_ms) > 8000) {{ {retry(k)} }}
                  break;''')
a('''                default: ESP_LOGW("tech", "nieznana strefa %d: %.1f/%.1f", z.id, z.cur, z.set);
              }
            }
            for (auto &m : techrs::parse_modes(t)) {
              std::string s = techrs::mode_name(m.mode);
              if (m.mode == 4) s += " (" + std::to_string(m.time) + " min)";
              switch (m.zone_id) {''')
for k,n,z in ZONES:
    a(f'                case {z}: id({k}_tryb).publish_state(s); if (!std::isnan(id({k}_pend)) && fabsf(m.set - id({k}_pend)) < 0.05f) {confirm(k,"m.set")} break;')
a('''                default: break;
              }
            }
            for (auto &n : techrs::parse_names(t)) {
              switch (n.zone_id) {''')
for k,n,z in ZONES:
    a(f'                case {z}: {{ id({k}_ikona) = n.icon; id({k}_ikona_sel).publish_state(techrs::icon_label(n.icon)); id({k}_ikona_ha).publish_state(techrs::icon_mdi(n.icon)); id({k}_nazwa_ok) = true; std::string old = id({k}_nazwa).state; if (old != n.name) {{ if (!old.empty() && old != "{n}" && id({k}_hist).rfind(old, 0) != 0) {{ std::string h = old + (id({k}_hist).empty() ? "" : " | " + id({k}_hist)); if (h.size() > 110) h.resize(110); id({k}_hist) = h; id({k}_hist_ts).publish_state(h); }} ESP_LOGI("tech", "{n}: nazwa ze sterownika: %s", n.name.c_str()); id({k}_nazwa).publish_state(n.name); }} }} break;')
a('''                default: break;
              }
            }
            {
              int wm = techrs::parse_work_mode(t);
              static const char *WM[4] = {"Normalny", "Urlopowy", "Ekonomiczny", "Komfortowy"};
              if (wm >= 0 && wm <= 3) id(ster_tryb_pracy).publish_state(WM[wm]);
            }
            for (auto &r : techrs::parse_su(t)) {
              if (r.id == 1154) {
                id(ster_wersja).publish_state(r.value);
                if (!r.ident.empty() && r.ident != id(ster_odcisk)) {
                  if (id(ster_odcisk).empty()) id(ster_zmiana).publish_state("nie (pierwszy sterownik)");
                  else {
                    // inna listwa niz ostatnio: nazwy stref trzeba odebrac od nowa, zanim pozwolimy je zmieniac
                    ESP_LOGW("tech", "Inny sterownik: bylo %s, jest %s", id(ster_odcisk).c_str(), r.ident.c_str());
                    id(ster_zmiana).publish_state("TAK, poprzedni: " + id(ster_odcisk));
                    //@@NEWCODE@@
                    id(strefa1_nazwa_ok) = false; id(strefa2_nazwa_ok) = false; id(strefa3_nazwa_ok) = false; id(strefa4_nazwa_ok) = false; id(strefa5_nazwa_ok) = false;
                  }
                  id(ster_odcisk) = r.ident; id(ster_odcisk_ts).publish_state(r.ident);
                }
              }
              else if (r.id == 1000) id(wyj_styk).publish_state(r.value == "1");
              else if (r.id == 1002) id(wyj_pompa).publish_state(r.value == "1");
            }
            for (auto &m : techrs::parse_menu(t)) {
              if (m.type != 2 && m.type != 3) continue;   // uklad pol potwierdzony tylko dla pozycji liczbowych
              switch (m.id) {''')
for i,(k,n,z) in enumerate(ZONES):
    a(f'                case {1008+12*i}: if (!std::isnan(id({k}_pend)) && fabsf(m.value / 10.0f - id({k}_pend)) < 0.05f) {confirm(k,"(m.value / 10.0f)")} break;')
a('''              default: break;
              }
              switch (m.id) {''')
for item,idn,scale in MENU_NUM:
    a(f'                case {item}: id({idn}).publish_state(m.value / {float(scale)}f); break;')
a('''                default: break;
              }
            }
          }
  # diagnostyka lacza
  - interval: 10s
    then:
      - lambda: |-
          id(rs_frames).publish_state(techrs::parser().frames_ok);
          id(rs_link).publish_state(id(last_frame_ms) != 0 && (millis() - id(last_frame_ms)) < 5000);
          techdbg::syslog().configure(id(syslog_wl).state, id(syslog_serwer).state, (int) id(syslog_port).state, App.get_name());''')
a('          { static bool once = false; if (!once) { once = true; '+' '.join(f'id({k}_ikona_sel).publish_state(techrs::icon_label(id({k}_ikona))); id({k}_ikona_ha).publish_state(techrs::icon_mdi(id({k}_ikona)));' for k,n,z in ZONES)+' } }')
a('''  # brak potwierdzenia nastawy w 10 s -> ponowienie (do %d prob)
  - interval: 2s
    then:
      - lambda: |-''' % MAX_TRY)
for k,n,z in ZONES:
    a(f'''          if (!std::isnan(id({k}_pend)) && millis() - id({k}_pend_ms) > 10000) {{ {retry(k)} }}''')
out='\n'.join(o)
import sys,re
if '--etap-b' in sys.argv:
    # ETAP B: Olimex zamiast modulu ST-505. Port RS obsluguje zadanie techlink (tech_link_task.h), nie bloki uart:.
    def sub(old,new):
        global out
        assert out.count(old)>=1, old[:60]
        out=out.replace(old,new,1)
    sub('  name: tech-l7\n','  name: tech-l7b\n')
    sub('//@@NEWCODE@@','techlink::link_task().new_reg_code();      // inna listwa - nowy lokalny kod rejestracji')
    sub('switch:\n','switch:\n  # Sterownik (menu "Modul internetowy") moze przestawic siec Olimexa: DHCP albo adres reczny. Wylacz, zeby to zablokowac.\n  - platform: template\n    id: siec_ze_sterownika\n    name: "Siec ustawiana ze sterownika"\n    icon: mdi:ip-network\n    optimistic: true\n    restore_mode: RESTORE_DEFAULT_ON\n    entity_category: config\n')
    sub('text_sensor:\n','text_sensor:\n  - platform: template\n    id: kod_rejestracji\n    name: "Kod rejestracji (lokalny)"\n    icon: mdi:numeric\n    entity_category: diagnostic\n  - platform: template\n    id: siec_stan\n    name: "Siec stan"\n    icon: mdi:ip-network\n    entity_category: diagnostic\n')
    sub('  includes:\n    - tech_debug.h\n    - tech_rs.h\n',"""  includes:
    - tech_debug.h
    - tech_rs.h
    - tech_link.h
    - tech_link_task.h
    - tech_dbg_net.h
  on_boot:
    # Port RS rusza PRZED siecia (priorytet 500 > Ethernet 250): bez kabla Ethernet ESPHome czeka na siec i nizsze priorytety nie startuja.
    - priority: 500
      then:
        - lambda: |-
            // GPIO32 = odbior B2 (odwrocony), GPIO4 = nadawanie na B3 przez tranzystor NPN
            techlink::link_task().begin(32, 4);
            techlink::link_task().load_reg_code();
            techlink::link_task().set_enabled(id(tx_enable).state);
    - priority: -100
      then:
        - lambda: 'techlink::dbg_server().begin(6638);'
""")
    out+="""
# ETAP B: czas dla sterownika. Modul ST-505 wysyla sterownikowi czas lokalny co godzine (ramka 0a 16 00 ...);
# bez tego zegar sterownika (a wiec harmonogramy) z czasem sie rozjedzie. Zrodlo: SNTP (potrzebny dostep do serwera czasu).
time:
  - platform: sntp
    id: czas_sntp
    timezone: Europe/Warsaw
    on_time_sync:
      then:
        - lambda: |-
            static bool first = true;
            if (first && id(tx_enable).state) { first = false; techlink::link_task().send_time(id(czas_sntp).now().timestamp + ESPTime::timezone_offset()); }
    on_time:
      - seconds: 30
        minutes: 16
        then:
          - lambda: |-
              if (id(tx_enable).state && id(czas_sntp).now().is_valid())
                techlink::link_task().send_time(id(czas_sntp).now().timestamp + ESPTime::timezone_offset());
"""
    i=out.index('\nuart:\n'); j=out.index('\nsensor:\n')
    out=out[:i]+'\n# ETAP B: bez blokow uart: - port RS nalezy do zadania techlink (odpowiedz sterownikowi w 3-5 ms).\n'+out[j:]
    sub("""    name: "Nadawanie wlaczone"
    optimistic: true
    restore_mode: ALWAYS_OFF
    entity_category: config""","""    name: "Emulacja modulu wlaczona"
    optimistic: true
    restore_mode: RESTORE_DEFAULT_OFF
    entity_category: config
    # WLACZAC TYLKO PRZY WYJETYM MODULE ST-505. Wylaczona = Olimex milczy (sam nasluch B2).
    on_turn_on:
      - lambda: 'techlink::link_task().set_enabled(true);'
    on_turn_off:
      - lambda: 'techlink::link_task().set_enabled(false);'""")
    sub('''    on_turn_off:
      - lambda: 'techlink::link_task().set_enabled(false);\'''','''    on_turn_off:
      - lambda: 'techlink::link_task().set_enabled(false);'
  # TRYB DEBUG: kazda ramka (odebrana i wyslana) trafia do logu - po USB (460800) i w logu sieciowym ESPHome.
  # Niezaleznie od przelacznika: polaczenie TCP z portem 6638 daje ten sam strumien bez USB.
  - platform: template
    id: dbg_enable
    name: "Tryb debug - surowe ramki w logu"
    optimistic: true
    restore_mode: RESTORE_DEFAULT_OFF
    entity_category: config''')
    i=out.index('            - lambda: |-\n                ESP_LOGI("tech", "TX: %s", text.c_str());'); j=out.index('            - delay: 400ms\n',i)+len('            - delay: 400ms\n')
    out=out[:i]+"""            - lambda: |-
                ESP_LOGI("tech", "TX: %s", text.c_str());
                techlink::link_task().send_text(text);
"""+out[j:]
    sub("""          uint8_t b;
          auto &p = techrs::parser();
          while (id(uart_b2).available()) {
            if (!id(uart_b2).read_byte(&b)) break;
            if (!p.feed(b)) continue;
            id(last_frame_ms) = millis();
            std::string t = p.text();
            if (t.empty()) continue;""","""          techlink::Msg msg;
          while (techlink::link_task().pop(msg)) {
            if (msg.type != techlink::TYPE_TEXT) {
              ESP_LOGI("tech", "wiadomosc binarna sterownika: %s", format_hex_pretty(msg.data).c_str());
              if (id(dbg_dekod).state) ESP_LOGI("dek", "%s", techdbg::explain_bin(msg.data).c_str());
              continue;
            }
            std::string t = techrs::strip_text(std::string(msg.data.begin(), msg.data.end()));      // parsery chca tresci bez < >
            if (t.empty()) continue;""")
    sub("""          id(rs_frames).publish_state(techrs::parser().frames_ok);
          id(rs_link).publish_state(id(last_frame_ms) != 0 && (millis() - id(last_frame_ms)) < 5000);""","""          techlink::link_task().net_follow = id(siec_ze_sterownika).state;
          techlink::link_task().net_poll();
          { static uint32_t code = 0; uint32_t c = techlink::link_task().reg_code(); if (c != code) { code = c; id(kod_rejestracji).publish_state(std::to_string(c)); } }
          if (techlink::link_task().take_time_request() && id(tx_enable).state && id(czas_sntp).now().is_valid())
            techlink::link_task().send_time(id(czas_sntp).now().timestamp + ESPTime::timezone_offset());
          { static std::string last; std::string s = techlink::link_task().net_status(); if (s != last) { last = s; id(siec_stan).publish_state(s); } }
          auto st = techlink::link_task().stats();
          id(rs_frames).publish_state(st.frames);
          id(rs_link).publish_state(st.last_frame_ms != 0 && (millis() - st.last_frame_ms) < 5000);
          ESP_LOGD("tech", "lacze: bajtow %u, ramek %u, restartow portu %u, odpowiedzi %u, najdluzsza odpowiedz %u us, potwierdzen %u, identyfikatorow %u",
                   techlink::link_task().rx_bytes(), st.frames, st.uart_reinits, st.replies, st.max_reply_us, techlink::link_task().emu().acks_sent, techlink::link_task().emu().ids_sent);""")
    # log takze po USB (w Etapie B wolny jest UART0); 460800 jak w firmware diagnostycznym
    sub('  baud_rate: 0   # log tylko przez siec; zwalnia UART0 (potrzebne sa 3 porty)','  baud_rate: 460800   # log po USB (CH340) i przez siec')
    sub('''          techlink::Msg msg;
          while (techlink::link_task().pop(msg)) {''','''          {
            bool net = techlink::dbg_server().loop();
            bool want = net || id(dbg_enable).state;
            techlink::link_task().set_debug(want);
            techlink::DbgFrame df; int nlog = 0;
            while (want && nlog < 12 && techlink::link_task().pop_debug(df)) {
              std::string l = techlink::dbg_format(df.line, df.us, df.f); nlog++;
              if (net) techlink::dbg_server().line("[D][f:000]: " + l);
              if (id(dbg_enable).state) ESP_LOGD("f", "%s", l.c_str());
            }
          }
          techlink::Msg msg;
          while (techlink::link_task().pop(msg)) {''')
    out=re.sub(r'^# NADAWANIE \(B3\).*?\n# Pola nastaw','# ETAP B (tech-l7b): Olimex ZAMIAST modulu ST-505 - odpowiada sterownikowi jak modul (tech_link.h).\n#   Przelacznik "Emulacja modulu wlaczona" wlaczac TYLKO przy wyjetym module. NIE TESTOWANE JESZCZE NA SPRZECIE.\n# Pola nastaw',out,flags=re.S|re.M)
out=out.replace('                    //@@NEWCODE@@\n','')
print(out)
