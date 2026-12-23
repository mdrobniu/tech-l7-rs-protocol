# Tools / Narzędzia

Python 3, standard library only. They read a text log of raw frames from both lines, as written by the debug
firmware. Recordings are not included. / Python 3, tylko biblioteka standardowa. Czytają tekstowy log surowych ramek
z obu linii, zapisany przez firmware diagnostyczny. Nagrań nie ma w repozytorium.

| File / Plik | EN | PL |
|---|---|---|
| `tech_rs_local.py` | framing and CRC | ramkowanie i CRC |
| `e2e_analyze.py` | log loader, frame catalogue, timing | wczytywanie logu, katalog ramek, czasy |
| `e2e_msgs.py` | reassembles messages from fragments | składa wiadomości z fragmentów |
| `e2e_census.py` | census of frames, messages, records, sequences | spis ramek, wiadomości, rekordów, sekwencji |
| `tech_link_sim.py` | module link automaton, byte-for-byte check | automat łącza modułu, weryfikacja bajt w bajt |
| `decode_live.py` | **decoder**: follows a raw log and writes human-readable lines (zones, commands, acknowledgements); `decode_live.py raw.log decoded.log [--tail] [--ramki]` | **dekoder**: śledzi surowy log i zapisuje czytelne linie (strefy, komendy, potwierdzenia) |
| `tech_rs_decode.py` | decodes a binary dump of one line (`.bin`) | dekoduje binarny zrzut jednej linii (`.bin`) |
| `tech_raw.py` | records the board's USB log to a file (needs `pyserial`): `tech_raw.py <seconds> <file> [baud]` | zapisuje log USB płytki do pliku (wymaga `pyserial`) |
