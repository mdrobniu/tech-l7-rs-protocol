// Test natywny tech_link.h: odtwarza nagranie (skrypt z tools/tech_link_sim.py --export) i porownuje odpowiedzi bajt w bajt.
// Linie skryptu: "Q <t_ms> <typ hex> <dane hex>" - wstaw do kolejki;  "X <t_ms> <ramka sterownika hex> <ramka modulu hex>" - wymiana.
#include "tech_link.h"
#include <cstdio>
#include <fstream>
#include <iostream>
#include <sstream>
static std::vector<uint8_t> unhex(const std::string &s) {
  std::vector<uint8_t> o; for (size_t i = 0; i + 1 < s.size(); i += 2) o.push_back(std::stoi(s.substr(i, 2), nullptr, 16)); return o;
}
int main(int argc, char **argv) {
  std::ifstream in(argv[1]); std::string ln; techlink::Slave s; long ok = 0, bad = 0;
  while (std::getline(in, ln)) {
    std::istringstream ss(ln); std::string k, t, a, b; ss >> k >> t >> a >> b;
    if (k == "Q") s.queue(std::stoi(a, nullptr, 16), unhex(b));
    else if (k == "X") {
      auto c = unhex(a), want = unhex(b);
      auto got = s.on_frame(c.data(), c.size());
      if (got.size() >= 4) got.resize(got.size() - 4);   // nagranie nie zawiera 02 18 CRC
      if (got == want) ok++; else { bad++; if (bad <= 5) printf("ROZNICA: %s\n", ln.substr(0, 160).c_str()); }
    }
  }
  techlink::Msg m; long rx = 0; while (s.pop_received(m)) rx++;
  printf("wymian %ld, zgodnych %ld, roznych %ld, odebranych wiadomosci %u, wyslanych %u\n", ok + bad, ok, bad, s.msgs_in, s.msgs_out);
  return bad ? 1 : 0;
}
