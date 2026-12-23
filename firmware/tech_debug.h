// Tryb debug: opis wiadomosci "po ludzku" (jak narzedzie decode z tools/) oraz wysylka logu przez syslog UDP.
#pragma once
#include <string>
#include <vector>
#include <cstdio>
#include <cstdint>
#include "tech_rs.h"
#ifdef ARDUINO
#include <lwip/sockets.h>
#include <lwip/inet.h>
#endif

namespace techdbg {

// Wiadomosc tekstowa sterownika -> linie opisu. Pierwsza linia to sama wiadomosc.
inline std::vector<std::string> explain_text(const std::string &t, const char *who = "STEROWNIK") {
  std::vector<std::string> out; char b[200];
  out.push_back(std::string(who) + " <" + t.substr(0, 180) + (t.size() > 180 ? "..." : ">"));
  int nr = 0;
  for (auto &z : techrs::parse_listwy(t)) {
    nr++;
    if (!z.has_sensor) snprintf(b, sizeof(b), "  - strefa %d: brak odczytu czujnika, nastawa %.1f C%s", z.id, z.set, z.off ? ", wylaczona" : "");
    else snprintf(b, sizeof(b), "  - strefa %d: temp %.1f C, nastawa %.1f C, %s%s%s", z.id, z.cur, z.set, (z.flags & 1) ? "GRZEJE" : "nie grzeje",
                  (z.flags & 8) ? ", chlodzenie" : "", z.off ? ", wylaczona" : (z.flags & 16) ? ", grzanie wylaczone" : "");
    out.push_back(b);
  }
  for (auto &n : techrs::parse_names(t)) { snprintf(b, sizeof(b), "  - strefa %d: nazwa \"%s\", ikona %s", n.zone_id, n.name.c_str(), techrs::icon_label(n.icon)); out.push_back(b); }
  for (auto &s : techrs::parse_su(t)) {
    if (s.type == 50) snprintf(b, sizeof(b), "  - sterownik: wersja %s, odcisk %s", s.value.c_str(), s.ident.c_str());
    else if (s.id == 1000) snprintf(b, sizeof(b), "  - styk beznapieciowy: %s", s.value == "1" ? "ZALACZONY" : "wylaczony");
    else if (s.id == 1002) snprintf(b, sizeof(b), "  - pompa: %s", s.value == "1" ? "PRACUJE" : "stoi");
    else snprintf(b, sizeof(b), "  - stan %d (typ %d) = %s", s.id, s.type, s.value.c_str());
    out.push_back(b);
  }
  auto parts = techrs::split(t, '|');
  if (parts.size() >= 4 && parts[0] == "MI") {
    for (size_t i = 3; i < parts.size() && out.size() < 14; i++) {
      auto f = techrs::split(parts[i], ',');
      if (f.size() >= 11) { snprintf(b, sizeof(b), "  - menu %s: wartosc %s (zakres %s..%s, domyslnie %s)", f[0].c_str(), f[7].c_str(), f[8].c_str(), f[9].c_str(), f[10].c_str()); out.push_back(b); }
      else if (f.size() >= 8) { snprintf(b, sizeof(b), "  - menu %s: wartosc %s", f[0].c_str(), f[7].c_str()); out.push_back(b); }
    }
  }
  if (parts.size() >= 2 && parts[0] == "INIT") out.push_back("  - poczatek pelnego zrzutu danych sterownika");
  return out;
}

inline const char *tag_name(uint8_t tag) {
  switch (tag) {
    case 0x01: return "DHCP"; case 0x02: return "adres IP"; case 0x03: return "maska"; case 0x04: return "brama"; case 0x05: return "DNS";
    case 0x0a: return "stan rejestracji"; case 0x0b: return "zadanie rejestracji"; case 0x0c: return "kod rejestracji";
    case 0x14: return "MAC"; case 0x15: return "wersja modulu"; case 0x16: return "czas"; case 0x1e: return "potwierdzenie";
    case 0x2a: return "model"; case 0x2b: return "identyfikator modulu"; default: return "pole";
  }
}
// Wiadomosc binarna (lista pol [dlugosc][znacznik][00][wartosc]) -> jedna linia opisu.
inline std::string explain_bin(const std::vector<uint8_t> &d, const char *who = "STEROWNIK") {
  std::string o = std::string(who) + " pola:"; char b[64]; bool zeros = !d.empty();
  for (uint8_t x : d) if (x) { zeros = false; break; }
  if (zeros) { snprintf(b, sizeof(b), " %u bajtow zer (start sterownika)", (unsigned) d.size()); return o + b; }
  for (size_t i = 0; i + 3 <= d.size();) {
    size_t len = d[i]; uint8_t tag = d[i + 1];
    if (len < 2 || i + 1 + len > d.size()) { o += " ?"; break; }
    const uint8_t *v = d.data() + i + 3; size_t vl = len - 2;
    o += " "; o += tag_name(tag);
    if (vl == 0) o += "?";
    else if (tag >= 0x02 && tag <= 0x05 && vl == 4) { snprintf(b, sizeof(b), "=%u.%u.%u.%u", v[0], v[1], v[2], v[3]); o += b; }
    else if (tag == 0x2b) { o += "=\""; o.append((const char *) v, vl); o += "\""; }
    else if (tag == 0x16 && vl >= 8 && v[0] == 0xff) o += "=prosba o czas";
    else if ((tag == 0x16 || tag == 0x0c) && vl >= 4) { snprintf(b, sizeof(b), "=%u", (unsigned) (v[0] | (v[1] << 8) | (v[2] << 16) | ((uint32_t) v[3] << 24))); o += b; }
    else { o += "="; for (size_t k = 0; k < vl && k < 8; k++) { snprintf(b, sizeof(b), "%02x", v[k]); o += b; } }
    if (o.size() > 190) { o += " ..."; break; }
    i += 1 + len;
  }
  return o;
}

#ifdef ARDUINO
// Syslog UDP (RFC 3164, zwykly tekst). Domyslnie wylaczony; serwer i port ustawiane encjami.
class Syslog {
 public:
  void configure(bool on, const std::string &host, int port, const std::string &name) {
    if (on == on_ && host == host_ && port == port_) return;
    on_ = on; host_ = host; port_ = port; name_ = name; ok_ = false;
    if (!on_ || host_.empty() || port_ <= 0 || port_ > 65535) return;
    memset(&dst_, 0, sizeof(dst_)); dst_.sin_family = AF_INET; dst_.sin_port = htons(port_);
    if (inet_aton(host_.c_str(), &dst_.sin_addr) == 0) return;          // tylko adres IP (bez DNS)
    if (sock_ < 0) { sock_ = ::lwip_socket(AF_INET, SOCK_DGRAM, IPPROTO_UDP); if (sock_ >= 0) { int fl = ::lwip_fcntl(sock_, F_GETFL, 0); ::lwip_fcntl(sock_, F_SETFL, fl | O_NONBLOCK); } }
    ok_ = sock_ >= 0;
  }
  bool active() const { return on_ && ok_; }
  uint32_t sent = 0, failed = 0;
  // level ESPHome: 1 blad, 2 ostrzezenie, 3 info, 4 konfiguracja, 5 debug, 6+ szczegoly
  void send(int level, const char *tag, const char *msg) {
    if (!active() || busy_) return;
    busy_ = true;
    int sev = level <= 1 ? 3 : level == 2 ? 4 : level <= 4 ? 6 : 7;
    char buf[420];
    int n = snprintf(buf, sizeof(buf), "<%d>%s %s: ", 16 * 8 + sev, name_.c_str(), tag ? tag : "esp");
    for (const char *p = msg; *p && n < (int) sizeof(buf) - 1; p++) {      // bez kodow kolorow terminala
      if (*p == 0x1b) { while (*p && *p != 'm') p++; if (!*p) break; continue; }
      buf[n++] = *p;
    }
    if (::lwip_sendto(sock_, buf, n, 0, (struct sockaddr *) &dst_, sizeof(dst_)) == n) sent++; else failed++;
    busy_ = false;
  }
 private:
  bool on_ = false, ok_ = false, busy_ = false; std::string host_, name_; int port_ = 0; int sock_ = -1; struct sockaddr_in dst_;
};
inline Syslog &syslog() { static Syslog s; return s; }
#endif

}  // namespace techdbg
