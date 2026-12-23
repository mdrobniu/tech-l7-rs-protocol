// Parser portu RS sterownika TECH L-7 (kierunek sterownik -> modul), 9600 8N1, linia odwrocona.
// Ramka: 02 26 | adres 2B | dane | 02 18 | CRC16-MCRF4XX (big-endian) liczone z ramki bez 02 18.
#pragma once
#include <cstdio>
#include <string>
#include <vector>
#include <cstdint>
#include <cstdlib>

namespace techrs {

inline uint16_t crc16(const uint8_t *d, size_t n) {
  uint16_t c = 0xFFFF;
  for (size_t i = 0; i < n; i++) {
    c ^= d[i];
    for (int k = 0; k < 8; k++) c = (c & 1) ? (c >> 1) ^ 0x8408 : (c >> 1);
  }
  return c;
}

struct ZoneRec {
  int id;       // id strefy (jak w emodul)
  float cur;    // temperatura aktualna [C]
  float set;    // temperatura zadana [C]
  int flags = 0;  // maska: 1 = strefa zada grzania, 8 = tryb chlodzenia, 16 = grzanie strefy wylaczone w menu
  bool off = false; // strefa wylaczona (pole 8 rekordu = -1)
  bool has_sensor = true; // false gdy temperatura = -2000 (brak czujnika)
};

class Parser {
 public:
  uint32_t frames_ok = 0;
  uint32_t resyncs = 0;

  // Podaj jeden bajt; zwraca true, gdy wlasnie zakonczyla sie poprawna ramka (dostepna w frame()).
  bool feed(uint8_t b) {
    buf_.push_back(b);
    // Naglowek 02 26 FF F4 nie wystepuje w srodku poprawnej ramki (sprawdzone na 100 tys. ramek). Jesli pojawia sie
    // dalej niz na poczatku bufora, poprzednia ramka byla uszkodzona/ucieta - zaczynamy od niego. Bez tego jeden
    // przeklamany bajt rozsynchronizowywal parser na minuty (zmierzone: srednio 3100 z 6000 ramek utraconych).
    size_t m = buf_.size();
    if (m > 4 && buf_[m - 4] == 0x02 && buf_[m - 3] == 0x26 && buf_[m - 2] == 0xFF && buf_[m - 1] == 0xF4) {
      buf_.erase(buf_.begin(), buf_.end() - 4); resyncs++; return false;
    }
    // ramka musi zaczynac sie od 02 26
    while (!buf_.empty() && buf_[0] != 0x02) buf_.erase(buf_.begin());
    if (buf_.size() >= 2 && buf_[1] != 0x26) { buf_.erase(buf_.begin()); return false; }
    size_t n = buf_.size();
    if (n >= 8 && buf_[n - 4] == 0x02 && buf_[n - 3] == 0x18) {
      uint16_t c = crc16(buf_.data(), n - 4);
      if (buf_[n - 2] == (c >> 8) && buf_[n - 1] == (c & 0xFF)) {
        frame_.assign(buf_.begin(), buf_.end() - 4);
        buf_.clear();
        frames_ok++;
        return true;
      }
    }
    if (n > 800) { buf_.erase(buf_.begin(), buf_.begin() + 2); resyncs++; }
    return false;
  }

  const std::vector<uint8_t> &frame() const { return frame_; }

  // Tekst <...> z ostatniej ramki (bez nawiasow) albo pusty string.
  std::string text() const {
    size_t a = 0, e = 0; bool fa = false, fe = false;
    for (size_t i = 0; i < frame_.size(); i++) {
      if (!fa && frame_[i] == '<') { a = i; fa = true; }
      else if (fa && frame_[i] == '>') { e = i; fe = true; break; }
    }
    if (!fa || !fe) return "";
    return std::string(frame_.begin() + a + 1, frame_.begin() + e);
  }

 private:
  std::vector<uint8_t> buf_;
  std::vector<uint8_t> frame_;
};

inline std::vector<std::string> split(const std::string &s, char sep) {
  std::vector<std::string> out; std::string cur;
  for (char ch : s) { if (ch == sep) { out.push_back(cur); cur.clear(); } else cur.push_back(ch); }
  out.push_back(cur);
  return out;
}

// Tresc wiadomosci bez nawiasow: "<LISTWY|...>" -> "LISTWY|..." (parsery ponizej oczekuja tresci bez nawiasow)
inline std::string strip_text(const std::string &m) {
  size_t a = m.find('<'); if (a == std::string::npos) return "";
  size_t e = m.find('>', a); if (e == std::string::npos) return "";
  return m.substr(a + 1, e - a - 1);
}

// "LISTWY|1.0.0|0|1114,99,101,1,217,170,...|1116,1114,102,3,6100,171,0" -> rekordy stref (typ 101)
inline std::vector<ZoneRec> parse_listwy(const std::string &text) {
  std::vector<ZoneRec> out;
  auto parts = split(text, '|');
  if (parts.size() < 4 || parts[0] != "LISTWY") return out;
  for (size_t i = 3; i < parts.size(); i++) {
    auto f = split(parts[i], ',');
    if (f.size() >= 6 && f[2] == "101") {
      ZoneRec z;
      z.id = atoi(f[0].c_str());
      z.cur = atoi(f[4].c_str()) / 10.0f;
      z.set = atoi(f[5].c_str()) / 10.0f;
      if (f.size() >= 8) { z.flags = atoi(f[6].c_str()); z.off = atoi(f[7].c_str()) == -1; }
      z.has_sensor = atoi(f[4].c_str()) > -1000;
      out.push_back(z);
    }
  }
  return out;
}

// Rekord trybu strefy z B2: "1116,1114,102,3,6100,171,0" -> id trybu, id strefy, tryb (1 lok., 2 glob., 3 stala, 4 czasowy), czas, nastawa
struct ModeRec { int mode_id; int zone_id; int mode; int time; float set; };
inline std::vector<ModeRec> parse_modes(const std::string &text) {
  std::vector<ModeRec> out;
  auto parts = split(text, '|');
  if (parts.size() < 4 || parts[0] != "LISTWY") return out;
  for (size_t i = 3; i < parts.size(); i++) {
    auto f = split(parts[i], ',');
    if (f.size() >= 6 && f[2] == "102") {
      ModeRec m;
      m.mode_id = atoi(f[0].c_str()); m.zone_id = atoi(f[1].c_str()); m.mode = atoi(f[3].c_str());
      m.time = atoi(f[4].c_str()); m.set = atoi(f[5].c_str()) / 10.0f;
      out.push_back(m);
    }
  }
  return out;
}
// Ikona strefy (pole "ikona" rekordu 200 i komendy nazwy) - numeracja z portalu eModul [P]:
// 0 salon, 1 lazienka, 2 kuchnia, 3 pokoj dzieciecy, 4 sypialnia, 5 garderoba, 6 korytarz, 7 garaz.
inline const char *icon_label(int i) {
  static const char *L[8] = {"0 Salon", "1 Lazienka", "2 Kuchnia", "3 Pokoj dzieciecy", "4 Sypialnia", "5 Garderoba", "6 Korytarz", "7 Garaz"};
  return (i >= 0 && i < 8) ? L[i] : "";
}
// Odpowiednik w Home Assistant (Material Design Icons)
inline const char *icon_mdi(int i) {
  static const char *M[8] = {"mdi:sofa", "mdi:shower", "mdi:silverware-fork-knife", "mdi:teddy-bear", "mdi:bed", "mdi:wardrobe", "mdi:coat-rack", "mdi:garage"};
  return (i >= 0 && i < 8) ? M[i] : "mdi:home-thermometer";
}
// Komenda nazwy strefy: "<X|1.2.13|idStrefy+1,NAZWA_HEX,ikona>" (nazwa UTF-8, dowolna dlugosc - sprawdzone do 36 znakow)
inline std::string zone_name_text(int zone_id, const std::string &name, int icon) {
  std::string h; char b[4];
  for (unsigned char c : name) { snprintf(b, sizeof(b), "%02X", c); h += b; }
  return "<X|1.2.13|" + std::to_string(zone_id + 1) + "," + h + "," + std::to_string(icon) + ">";
}
// Rekord nazwy strefy z B2: "1115,1114,200,5374726566612032,5" -> id strefy, nazwa (HEX ASCII), ikona
struct NameRec { int zone_id; std::string name; int icon; };
inline std::vector<NameRec> parse_names(const std::string &text) {
  std::vector<NameRec> out;
  auto parts = split(text, '|');
  if (parts.size() < 4 || parts[0] != "LISTWY") return out;
  for (size_t i = 3; i < parts.size(); i++) {
    auto f = split(parts[i], ',');
    if (f.size() >= 5 && f[2] == "200") {
      NameRec n; n.zone_id = atoi(f[1].c_str()); n.icon = atoi(f[4].c_str());
      for (size_t k = 0; k + 1 < f[3].size(); k += 2) n.name.push_back((char) strtol(f[3].substr(k, 2).c_str(), nullptr, 16));
      out.push_back(n);
    }
  }
  return out;
}
// Tryb pracy sterownika z rekordu "98,0,108,1,0,0,N^1004" (0 normalny, 1 urlop, 2 ekonomiczny, 3 komfort); -1 = brak w tekscie
inline int parse_work_mode(const std::string &text) {
  auto parts = split(text, '|');
  if (parts.size() < 4 || parts[0] != "LISTWY") return -1;
  for (size_t i = 3; i < parts.size(); i++) {
    auto f = split(parts[i], ',');
    if (f.size() >= 7 && f[2] == "108") return atoi(f[6].c_str());
  }
  return -1;
}
// Rekordy SU: "1154,0,50,1,3.0.5,873,29,6,"L-7",XXXXXXXX" (wersja), "1000,0,11,1,STAN,1736,5" (styk), "1002,0,11,1,STAN,3089,17" (pompa)
struct SuRec { int id; int type; std::string value; std::string ident; };   // ident: dla rekordu wersji = nazwa + ostatnie pole
inline std::vector<SuRec> parse_su(const std::string &text) {
  std::vector<SuRec> out;
  auto parts = split(text, '|');
  if (parts.size() < 4 || parts[0] != "SU") return out;
  for (size_t i = 3; i < parts.size(); i++) {
    auto f = split(parts[i], ',');
    if (f.size() >= 5) { SuRec r; r.id = atoi(f[0].c_str()); r.type = atoi(f[2].c_str()); r.value = f[4];
      if (r.type == 50 && f.size() >= 10) r.ident = f[8] + " " + f[9];      // np. "L-7" XXXXXXXX - odcisk sterownika
      out.push_back(r); }
  }
  return out;
}
inline const char *mode_name(int mode) {
  switch (mode) {
    case 1: return "Harmonogram lokalny";
    case 2: return "Harmonogram globalny";
    case 3: return "Stala temperatura";
    case 4: return "Ograniczenie czasowe";
    default: return "nieznany";
  }
}

// Rekord pozycji menu z B2: "MI|1.0.0|0|1020,30068,2,1,1660,0,87,171,50,350,190,1035" -> id, wartosc (pole 8).
// Uklad pol znany z jednego przykladu (pozycja liczbowa, typ 2) - inne typy moga miec inny uklad.
struct MenuRec { int id; int type; int value; };
inline std::vector<MenuRec> parse_menu(const std::string &text) {
  std::vector<MenuRec> out;
  auto parts = split(text, '|');
  if (parts.size() < 4 || parts[0] != "MI") return out;
  for (size_t i = 3; i < parts.size(); i++) {
    auto f = split(parts[i], ',');
    if (f.size() >= 12) { MenuRec m; m.id = atoi(f[0].c_str()); m.type = atoi(f[2].c_str()); m.value = atoi(f[7].c_str()); out.push_back(m); }
  }
  return out;
}

// ---------------- NADAWANIE (linia B3, modul -> sterownik) ----------------
// Ramka: 02 26 ff f4 17 88 00 06 04 00 00 00 ff ff 00 00 04 00 | dlugosc 2B (BE) | dane | dopelnienie zerami do 4 B | 02 18 | CRC
// Odtworzone z podsluchu B3 (dump/b3inv_cmd.bin). NIE testowane jeszcze na sprzecie.
inline std::vector<uint8_t> build_frame(const std::vector<uint8_t> &payload) {
  static const uint8_t HDR[] = {0x02, 0x26, 0xff, 0xf4, 0x17, 0x88, 0x00, 0x06, 0x04, 0x00,
                                0x00, 0x00, 0xff, 0xff, 0x00, 0x00, 0x04, 0x00};
  std::vector<uint8_t> f(HDR, HDR + sizeof(HDR));
  f.push_back((payload.size() >> 8) & 0xFF);
  f.push_back(payload.size() & 0xFF);
  f.insert(f.end(), payload.begin(), payload.end());
  while ((f.size() - 20) % 4 != 0) f.push_back(0x00);
  uint16_t c = crc16(f.data(), f.size());
  f.push_back(0x02); f.push_back(0x18);
  f.push_back(c >> 8); f.push_back(c & 0xFF);
  return f;
}

// Tekst komendy nastawy: <X|1.2.13|modeId,3,0,temp*10,0>   (3 = tryb stalej temperatury)
inline std::string setpoint_text(int mode_id, float temp_c) {
  int t10 = (int) (temp_c * 10.0f + (temp_c >= 0 ? 0.5f : -0.5f));
  return "<X|1.2.13|" + std::to_string(mode_id) + ",3,0," + std::to_string(t10) + ",0>";
}

// Tryb strefy z ograniczeniem czasowym: <X|1.2.13|idTrybu,4,minuty,temp*10,0>
inline std::string timelimit_text(int mode_id, int minutes, float temp_c) {
  int t10 = (int) (temp_c * 10.0f + (temp_c >= 0 ? 0.5f : -0.5f));
  return "<X|1.2.13|" + std::to_string(mode_id) + ",4," + std::to_string(minutes) + "," + std::to_string(t10) + ",0>";
}

// Pozycja menu instalatora: <X|0.0.1|idPozycji,wartosc> (np. histereza, kalibracja, tryb pracy, opoznienia stykow)
inline std::string menu_text(int item_id, int value) {
  return "<X|0.0.1|" + std::to_string(item_id) + "," + std::to_string(value) + ">";
}

inline int t10(float temp_c) { return (int) (temp_c * 10.0f + (temp_c >= 0 ? 0.5f : -0.5f)); }

// Tryb strefy: <X|1.2.13|idTrybu,tryb,czas_min,temp*10,indeks>  (1 harm. lokalny, 2 harm. globalny + indeks, 3 stala, 4 czasowy)
inline std::string mode_text(int mode_id, int mode, int minutes, float temp_c, int index) {
  return "<X|1.2.13|" + std::to_string(mode_id) + "," + std::to_string(mode) + "," + std::to_string(minutes) + "," +
         std::to_string(mode == 3 || mode == 4 ? t10(temp_c) : 0) + "," + std::to_string(index) + ">";
}

// Strefa wylaczona / wlaczona: <X|1.2.13|idStrefy,-1> / <X|1.2.13|idStrefy,-2>
inline std::string zone_onoff_text(int zone_id, bool on) {
  return "<X|1.2.13|" + std::to_string(zone_id) + (on ? ",-2>" : ",-1>");
}

// Przedzialy "05:00-10:00=24.0;11:00-23:00=24.0" (najwyzej 3) -> "300,600,240,660,1380,240,6100,6100,200"
inline std::string intervals_fields(const std::string &spec) {
  std::string out; int n = 0;
  for (auto &item : split(spec, ';')) {
    int h1, m1, h2, m2; float t;
    if (n < 3 && sscanf(item.c_str(), " %d:%d-%d:%d=%f", &h1, &m1, &h2, &m2, &t) == 5) {
      out += std::to_string(h1 * 60 + m1) + "," + std::to_string(h2 * 60 + m2) + "," + std::to_string(t10(t)) + ",";
      n++;
    }
  }
  for (; n < 3; n++) out += "6100,6100,200,";
  out.pop_back();
  return out;
}

// Harmonogram + przelaczenie trybu:
// <X|1.2.13|idHarm,maskaDni,obnizona0,(start,stop,temp)x3,obnizona1,(start,stop,temp)x3|idTrybu,tryb,0,0,indeks>
// maskaDni = dni zestawu 0: nd 1, pn 2, wt 4, sr 8, czw 16, pt 32, sob 64 (pn-pt = 62); zestaw 1 = pozostale dni.
inline std::string schedule_text(int sched_id, int day_mask, float setback0, const std::string &p0,
                                 float setback1, const std::string &p1, int mode_id, int mode, int index) {
  return "<X|1.2.13|" + std::to_string(sched_id) + "," + std::to_string(day_mask) + "," + std::to_string(t10(setback0)) + "," +
         intervals_fields(p0) + "," + std::to_string(t10(setback1)) + "," + intervals_fields(p1) + "|" +
         std::to_string(mode_id) + "," + std::to_string(mode) + ",0,0," + std::to_string(index) + ">";
}

// Ramka zapowiadajaca tekst: 01 01 00 00 00 49 00 <dlugosc tekstu>
inline std::vector<uint8_t> announce_frame(const std::string &text) {
  return build_frame({0x01, 0x01, 0x00, 0x00, 0x00, 0x49, 0x00, (uint8_t) text.size()});
}

// Ramka z tekstem: 03 01 <tekst>
inline std::vector<uint8_t> text_frame(const std::string &text) {
  std::vector<uint8_t> p = {0x03, 0x01};
  p.insert(p.end(), text.begin(), text.end());
  return build_frame(p);
}

inline Parser &parser() { static Parser p; return p; }

}  // namespace techrs
