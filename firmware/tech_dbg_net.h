// Podglad surowych ramek przez siec (bez USB): prosty serwer TCP, jeden klient naraz.
//   nc <adres Olimexa> 6638      albo   python3 tools/tech_net_log.py <adres> <sekundy> <plik>
// Linie w tym samym formacie co log USB: "[D][f:000]: <2|3> <ms.d> <hex z kropkami>" - dekoder e2e_live.py czyta je bez zmian.
#pragma once
#include <lwip/sockets.h>
#include <fcntl.h>
#include <cstdio>
#include <cstring>
#include <string>

namespace techlink {

class DbgServer {
 public:
  void begin(uint16_t port = 6638) {
    ls_ = ::socket(AF_INET, SOCK_STREAM, 0);
    if (ls_ < 0) return;
    int one = 1; setsockopt(ls_, SOL_SOCKET, SO_REUSEADDR, &one, sizeof(one));
    struct sockaddr_in a; memset(&a, 0, sizeof(a)); a.sin_family = AF_INET; a.sin_addr.s_addr = htonl(INADDR_ANY); a.sin_port = htons(port);
    if (::bind(ls_, (struct sockaddr *) &a, sizeof(a)) < 0 || ::listen(ls_, 1) < 0) { ::close(ls_); ls_ = -1; return; }
    fcntl(ls_, F_SETFL, fcntl(ls_, F_GETFL, 0) | O_NONBLOCK);
  }
  // wolac z petli glownej; zwraca true, gdy klient jest podlaczony
  bool loop() {
    if (ls_ < 0) return false;
    int c = ::accept(ls_, nullptr, nullptr);
    if (c >= 0) {
      if (cs_ >= 0) ::close(cs_);          // nowy klient zastepuje starego
      cs_ = c; fcntl(cs_, F_SETFL, fcntl(cs_, F_GETFL, 0) | O_NONBLOCK);
      int one = 1; setsockopt(cs_, IPPROTO_TCP, TCP_NODELAY, &one, sizeof(one));
      line("--- TECH L-7 Olimex: podglad ramek (2 = sterownik -> Olimex, 3 = Olimex -> sterownik)");
    }
    if (cs_ >= 0) {                        // wykryj rozlaczenie
      char b[8]; int r = ::recv(cs_, b, sizeof(b), MSG_DONTWAIT);
      if (r == 0 || (r < 0 && errno != EAGAIN && errno != EWOULDBLOCK)) { ::close(cs_); cs_ = -1; }
    }
    return cs_ >= 0;
  }
  bool connected() const { return cs_ >= 0; }
  void line(const std::string &s) {
    if (cs_ < 0) return;
    std::string o = s + "\n";
    int r = ::send(cs_, o.data(), o.size(), MSG_DONTWAIT);
    if (r < 0 && errno != EAGAIN && errno != EWOULDBLOCK) { ::close(cs_); cs_ = -1; }
    else if (r >= 0 && (size_t) r < o.size()) dropped_++;   // bufor pelny - linia ucieta
  }
  uint32_t dropped() const { return dropped_; }
 private:
  int ls_ = -1, cs_ = -1; uint32_t dropped_ = 0;
};

inline DbgServer &dbg_server() { static DbgServer s; return s; }

// "2 123456.7 02.26.FF..." - format jak w firmware tech-l7-tim
inline std::string dbg_format(uint8_t line, uint32_t us, const std::vector<uint8_t> &f) {
  std::string o; o.reserve(16 + f.size() * 3);
  char b[32]; snprintf(b, sizeof(b), "%u %u.%u ", line, us / 1000, (us / 100) % 10); o += b;
  for (size_t i = 0; i < f.size(); i++) { snprintf(b, sizeof(b), i ? ".%02X" : "%02X", f[i]); o += b; }
  return o;
}

}  // namespace techlink
