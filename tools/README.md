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
