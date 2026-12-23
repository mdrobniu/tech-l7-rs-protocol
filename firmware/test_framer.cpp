// Test natywny reguly wykrywania konca ramki z tech_link_task.h na surowym strumieniu bajtow B2 (ramki sklejone).
#include "tech_link.h"
#include <cstdio>
#include <fstream>
#include <sstream>
#include <string>
int main(int argc, char **argv) {
  std::ifstream in(argv[1]); std::string ln; std::vector<uint8_t> stream; long want = 0;
  while (std::getline(in, ln)) {
    std::istringstream ss(ln); std::string k, t, a; ss >> k >> t >> a; if (k != "X") continue; want++;
    std::vector<uint8_t> f; for (size_t i = 0; i + 1 < a.size(); i += 2) f.push_back(std::stoi(a.substr(i, 2), nullptr, 16));
    uint16_t c = techlink::crc16(f.data(), f.size());
    stream.insert(stream.end(), f.begin(), f.end()); stream.push_back(0x02); stream.push_back(0x18); stream.push_back(c >> 8); stream.push_back(c & 0xff);
  }
  std::vector<uint8_t> buf; long got = 0;
  for (uint8_t c : stream) {
    buf.push_back(c); size_t n = buf.size();
    if (n > 4 && buf[n - 4] == 0x02 && buf[n - 3] == 0x26 && buf[n - 2] == 0xFF && buf[n - 1] == 0xF4) { buf.erase(buf.begin(), buf.end() - 4); continue; }
    if (n == 1 && buf[0] != 0x02) { buf.clear(); continue; }
    if (n == 2 && buf[1] != 0x26) { buf.clear(); if (c == 0x02) buf.push_back(0x02); continue; }
    if (n > 400) { buf.clear(); continue; }
    if (n < 20 || buf[n - 4] != 0x02 || buf[n - 3] != 0x18 || (n % 4) != 0) continue;
    if (techlink::crc16(buf.data(), n - 4) != (uint16_t) ((buf[n - 2] << 8) | buf[n - 1])) continue;
    got++; buf.clear();
  }
  printf("ramek w strumieniu %ld, wykrytych %ld\n", want, got); return want == got ? 0 : 1;
}
