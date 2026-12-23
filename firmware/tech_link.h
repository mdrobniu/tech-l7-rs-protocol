// Warstwa lacza portu RS sterownika TECH L-7 widziana od strony modulu (slave, linia B3).
// Odtworzona z podsluchu obu linii (docs/RS_protocol_notes.md rozdz. 24), zweryfikowana bajt w bajt
// na nagraniach (tools/tech_link_sim.py, esphome/test_link.cpp). Bez zaleznosci od ESPHome.
//
// Sterownik odpytuje ok. 15 razy/s; na KAZDA jego ramke trzeba odpowiedziec jedna ramka w kilka ms.
// Transmisja (w obu kierunkach): ZAPOWIEDZ(typ, dlugosc) -> druga strona: naglowek krotki ->
// DANE (do 134 B na ramke) -> druga strona: potwierdzenie (licznik narastajaco, 1 = czesc, 3 = komplet) -> KONIEC.
#pragma once
#include <cstdint>
#include <cstring>
#include <functional>
#include <deque>
#include <string>
#include <vector>

#ifndef TECH_MODULE_ID_TAIL
#define TECH_MODULE_ID_TAIL "0000"
#endif

namespace techlink {

inline uint16_t crc16(const uint8_t *d, size_t n) {
  uint16_t c = 0xFFFF;
  for (size_t i = 0; i < n; i++) {
    c ^= d[i];
    for (int k = 0; k < 8; k++) c = (c & 1) ? (c >> 1) ^ 0x8408 : c >> 1;
  }
  return c;
}

struct Msg { uint8_t type; std::vector<uint8_t> data; };
static const size_t FRAG = 134;
static const uint8_t TYPE_TEXT = 0x49, TYPE_BIN = 0x50;

class Slave {
 public:
  std::function<void()> on_rx;
  uint32_t frames_in = 0, bad_in = 0, msgs_in = 0, msgs_out = 0;

  void queue(uint8_t type, const std::vector<uint8_t> &data) { q_.push_back({type, data}); }
  void queue_text(const std::string &t) { queue(TYPE_TEXT, std::vector<uint8_t>(t.begin(), t.end())); }
  size_t pending() const { return q_.size() + (st_ != IDLE ? 1 : 0); }
  const std::deque<Msg> &queued() const { return q_; }      // do testow
  bool pop_received(Msg &out) {
    if (rx_.empty()) return false;
    out = rx_.front(); rx_.pop_front(); return true;
  }

  // f = ramka sterownika BEZ koncowki 02 18 CRC (od 02 26). Zwraca gotowa odpowiedz (z 02 18 CRC) albo pusty wektor,
  // gdy ramka nie jest od sterownika / jest nieznana (wtedy nie odpowiadac).
  std::vector<uint8_t> on_frame(const uint8_t *f, size_t n) {
    static const uint8_t PRE[] = {0x02, 0x26, 0xff, 0xf4, 0x04, 0x00, 0x00};
    if (n < 7 + 5 + 4) { bad_in++; return {}; }
    for (int i = 0; i < 7; i++) if (f[i] != PRE[i]) { bad_in++; return {}; }
    const uint8_t *b = f + 7; size_t left = n - 7;
    bool c_short = false, c_ack = false; uint16_t c_cnt = 0;
    if (b[0] == 0x06 && b[1] == 0x04 && left >= 9) {
      if (b[4]) { c_ack = true; c_cnt = (b[2] << 8) | b[3]; }
      b += 9; left -= 9;
    } else if (b[0] == 0x04 && b[1] == 0x02 && b[2] == 0x01 && left >= 5) {
      c_short = true; b += 5; left -= 5;
    } else if (b[0] == 0x00 && b[1] == 0x17 && b[2] == 0x88 && left >= 5) {
      b += 1; left -= 1;                 // zimny start sterownika: pierwsza zapowiedz idzie bez naglowka (rozdz. 25.34)
    } else { bad_in++; return {}; }
    if (left < 4) { bad_in++; return {}; }
    size_t plen = (b[2] << 8) | b[3];
    if (plen > left - 4) { bad_in++; return {}; }
    const uint8_t *pl = b + 4;
    frames_in++;
    bool ann = plen == 8 && pl[0] == 0x01 && pl[1] == 0x01;
    bool data = plen > 2 && pl[0] == 0x03 && pl[1] == 0x01;
    bool end = plen == 2 && pl[0] == 0x03 && pl[1] == 0x01;

    // ---- odbior ----
    bool r_short = false, r_ack = false; uint16_t r_cnt = 0; uint8_t r_flag = 0;
    if (ann) {
      rx_type_ = pl[5]; rx_len_ = (pl[6] << 8) | pl[7]; rx_buf_.clear(); r_short = true;
    } else if (data) {
      rx_buf_.insert(rx_buf_.end(), pl + 2, pl + plen);
      r_ack = true; r_cnt = rx_buf_.size(); r_flag = rx_buf_.size() >= rx_len_ ? 3 : 1;
    } else if (end && !rx_buf_.empty()) {
      rx_.push_back({rx_type_, rx_buf_}); rx_buf_.clear(); msgs_in++;
      if (rx_.size() > 16) rx_.pop_front();
      if (on_rx) on_rx();      // odbiorca moze od razu wstawic odpowiedz do kolejki - pojdzie juz w tej ramce (jak w module)
    }

    // ---- nadawanie ----
    std::vector<uint8_t> out = {0x03, 0x02};
    bool idle_out = true;
    if (st_ == ANN) {
      if (c_short) { sent_ = 0; out = next_fragment(); idle_out = false; st_ = DATA; }
    } else if (st_ == DATA) {
      if (c_ack && c_cnt == sent_) {
        if (sent_ >= tx_.data.size()) { out = {0x03, 0x01}; idle_out = false; st_ = IDLE; msgs_out++; }
        else { out = next_fragment(); idle_out = false; }
      }
    }
    if (st_ == IDLE && idle_out && !q_.empty()) {
      tx_ = q_.front(); q_.pop_front();
      out = {0x01, 0x01, 0x00, 0x00, 0x00, tx_.type, (uint8_t) (tx_.data.size() >> 8), (uint8_t) tx_.data.size()};
      st_ = ANN;
    }
    return build(r_short, r_ack, r_cnt, r_flag, out);
  }

  // Sterownik bez modulu wysyla co 3,0 s krotka sonde `02 26 ff f4 04 00 00 06 17 88 00 02 03 02 00 00` (rozdz. 25.23).
  static bool is_probe(const uint8_t *f, size_t n) {
    static const uint8_t P[] = {0x02, 0x26, 0xff, 0xf4, 0x04, 0x00, 0x00, 0x06, 0x17, 0x88, 0x00, 0x02, 0x03, 0x02, 0x00, 0x00};
    if (n != sizeof(P)) return false;
    for (size_t i = 0; i < n; i++) if (f[i] != P[i]) return false;
    return true;
  }
  // Zimny start sterownika: pyta `02 26 ff f4 17 88 00 00` ("czy jest modul?"), modul odpowiada `02 26 ff f4 17 88 00 06`
  // (obie ramki z koncowka 02 18 CRC). Potem sterownik sam otwiera lacze, pyta o pola opisu i wysyla INIT + pelny zrzut.
  static bool is_discovery(const uint8_t *f, size_t n) {
    static const uint8_t P[] = {0x02, 0x26, 0xff, 0xf4, 0x17, 0x88, 0x00, 0x00};
    if (n != sizeof(P)) return false;
    for (size_t i = 0; i < n; i++) if (f[i] != P[i]) return false;
    return true;
  }
  std::vector<uint8_t> discovery_reply() {
    q_.clear(); rx_.clear(); rx_buf_.clear(); st_ = IDLE; sent_ = 0; discoveries++;
    std::vector<uint8_t> f = {0x02, 0x26, 0xff, 0xf4, 0x17, 0x88, 0x00, 0x06};
    uint16_t c = crc16(f.data(), f.size());
    f.push_back(0x02); f.push_back(0x18); f.push_back(c >> 8); f.push_back(c & 0xff);
    return f;
  }
  uint32_t discoveries = 0;
  // Poczatek lacznosci: modul wysyla ramke powitalna (zapowiedz wiadomosci typu 01 o dlugosci 1, z adresem 04 00 00 i bez
  // naglowka), sterownik odpowiada zgoda, modul wysyla 1 bajt `00`, a zaraz potem wiadomosc binarna z opisem modulu (cfg).
  // Kolejka i stan sa zerowane - po starcie sterownik sam wysyla <INIT|6|1|> i pelny zrzut.
  std::vector<uint8_t> restart(const std::vector<uint8_t> &cfg) {
    q_.clear(); rx_.clear(); rx_buf_.clear();
    if (!cfg.empty()) q_.push_back({TYPE_BIN, cfg});
    tx_ = {0x01, {0x00}}; sent_ = 0; st_ = ANN; restarts++;
    std::vector<uint8_t> f = {0x02, 0x26, 0xff, 0xf4, 0x04, 0x00, 0x00, 0x08, 0x01, 0x01, 0x00, 0x00, 0x00, 0x01, 0x00, 0x01};
    uint16_t c = crc16(f.data(), f.size());
    f.push_back(0x02); f.push_back(0x18); f.push_back(c >> 8); f.push_back(c & 0xff);
    return f;
  }
  uint32_t restarts = 0;

  // Przerwanie nadawania w toku (np. brak zgody sterownika przez dluzszy czas) - wiadomosc wraca na poczatek kolejki.
  void abort_tx() { if (st_ != IDLE) { q_.push_front(tx_); st_ = IDLE; } }

  static std::vector<uint8_t> build(bool r_short, bool r_ack, uint16_t cnt, uint8_t flag, const std::vector<uint8_t> &payload) {
    std::vector<uint8_t> f = {0x02, 0x26, 0xff, 0xf4, 0x17, 0x88, 0x00};
    if (r_short) { static const uint8_t h[] = {0x04, 0x02, 0x01, 0xff, 0xff}; f.insert(f.end(), h, h + 5); }
    else {
      f.push_back(0x06); f.push_back(0x04);
      if (r_ack) { f.push_back(cnt >> 8); f.push_back(cnt & 0xff); f.push_back(flag); }
      else { f.push_back(0); f.push_back(0); f.push_back(0); }
      static const uint8_t t[] = {0xff, 0xff, 0x00, 0x00}; f.insert(f.end(), t, t + 4);
    }
    f.push_back(0x04); f.push_back(0x00);
    f.push_back(payload.size() >> 8); f.push_back(payload.size() & 0xff);
    f.insert(f.end(), payload.begin(), payload.end());
    for (size_t i = payload.size(); i % 4; i++) f.push_back(0x00);
    uint16_t c = crc16(f.data(), f.size());
    f.push_back(0x02); f.push_back(0x18); f.push_back(c >> 8); f.push_back(c & 0xff);
    return f;
  }

 private:
  std::vector<uint8_t> next_fragment() {
    size_t n = tx_.data.size() - sent_; if (n > FRAG) n = FRAG;
    std::vector<uint8_t> o = {0x03, 0x01};
    o.insert(o.end(), tx_.data.begin() + sent_, tx_.data.begin() + sent_ + n);
    sent_ += n; return o;
  }
  enum { IDLE, ANN, DATA } st_ = IDLE;
  std::deque<Msg> q_, rx_;
  Msg tx_; size_t sent_ = 0;
  uint8_t rx_type_ = 0; size_t rx_len_ = 0; std::vector<uint8_t> rx_buf_;
};

// Zachowania wlasne modulu, bez ktorych sterownik najpewniej nie poda kolejnych danych (rozdz. 25.4):
//  - po KAZDEJ odebranej wiadomosci tekstowej (typ 0x49) modul wysyla potwierdzenie `03 1e 00 01` (typ 0x50);
//    sterownik nie wysyla nastepnej wiadomosci, dopoki go nie dostanie (zaobserwowane 114/114);
//    modul odstepuje potwierdzenia o co najmniej 4,5 s (tym samym dlawi sterownik do 1 wiadomosci / 4,5 s);
//  - co 10 s modul wysyla `06 2b 00` + 4 znaki ASCII (4 ostatnie znaki identyfikatora modulu; ustaw TECH_MODULE_ID_TAIL) - znaczenie nieznane, odtwarzamy.
class ModuleEmu {
 public:
  Slave link;
  uint32_t ack_spacing_ms = 4500, id_period_ms = 10000;
  bool send_acks = true, send_id = true;
  std::vector<uint8_t> id_payload = {0x06, 0x2b, 0x00, TECH_MODULE_ID_TAIL[0], TECH_MODULE_ID_TAIL[1], TECH_MODULE_ID_TAIL[2], TECH_MODULE_ID_TAIL[3]};
  uint32_t acks_sent = 0, ids_sent = 0;
  // Opis modulu wysylany po powitaniu: lista pol [dlugosc][znacznik][00][wartosc] (rozdz. 25.23). Ustawic przed startem.
  std::vector<uint8_t> hello_cfg;
  // Zbudowanie opisu jak w ST-505: wersja 4.0.3, MAC, model 505, 4 znaki identyfikatora, adresy IP (kazdy 4 bajty).
  void set_hello(const uint8_t mac[6], const char id_tail[4], const uint8_t ip[4], const uint8_t mask[4], const uint8_t gw[4], const uint8_t dns[4]) {
    std::vector<uint8_t> v = {0x04, 0x15, 0x00, 0x03, 0x40,
                              0x0a, 0x14, 0x00, mac[0], mac[1], mac[2], mac[3], mac[4], mac[5], 0x00, 0x00,
                              0x06, 0x28, 0x00, 0x06, 0x00, 0x00, 0x00,
                              0x0a, 0x16, 0x00, 0, 0, 0, 0, 0, 0, 0, 0,
                              0x06, 0x2a, 0x00, 0xf9, 0x01, 0x00, 0x00,
                              0x03, 0x1e, 0x00, 0x01,
                              0x06, 0x2b, 0x00, (uint8_t) id_tail[0], (uint8_t) id_tail[1], (uint8_t) id_tail[2], (uint8_t) id_tail[3],
                              0x03, 0x01, 0x00, 0x00,
                              0x06, 0x02, 0x00, ip[0], ip[1], ip[2], ip[3],
                              0x06, 0x03, 0x00, mask[0], mask[1], mask[2], mask[3],
                              0x06, 0x04, 0x00, gw[0], gw[1], gw[2], gw[3],
                              0x06, 0x05, 0x00, dns[0], dns[1], dns[2], dns[3],
                              0x03, 0x0a, 0x00, 0x01};
    hello_cfg = v;
    id_payload = {0x06, 0x2b, 0x00, (uint8_t) id_tail[0], (uint8_t) id_tail[1], (uint8_t) id_tail[2], (uint8_t) id_tail[3]};
    memcpy(mac_, mac, 6); memcpy(net_ip, ip, 4); memcpy(net_mask, mask, 4); memcpy(net_gw, gw, 4); memcpy(net_dns, dns, 4);
  }
  // --- Siec modulu widziana z menu sterownika "Modul internetowy" (rozdz. 25.26) ---
  // Sterownik wysyla pola: 01 = DHCP (1 wl., 0 wyl.), 02 IP, 03 maska, 04 brama, 05 DNS, 16 z samymi FF = prosba o czas.
  // Po polu 01 modul odsyla trojke 02/03/04: po wlaczeniu DHCP najpierw zera, potem adresy; po wylaczeniu - aktualne adresy.
  // Olimex NIE zmienia swojej prawdziwej konfiguracji sieci - tylko odpowiada tak jak modul i pokazuje swoje adresy.
  uint8_t net_ip[4] = {0, 0, 0, 0}, net_mask[4] = {255, 255, 255, 0}, net_gw[4] = {0, 0, 0, 0}, net_dns[4] = {0, 0, 0, 0};
  bool net_dhcp_flag = false;
  uint32_t net_cfg_rx = 0, time_requests = 0, reg_requests = 0;
  uint32_t reg_code = 0;     // lokalny 5-cyfrowy kod "rejestracji" (0 = nie odpowiadaj na zadanie rejestracji)
  // Zadanie sieci ze sterownika (do wykonania przez aplikacje): req_seq rosnie z kazdym polem, req_ms = czas ostatniego pola.
  struct NetReq { bool dhcp = true; uint8_t ip[4] = {0, 0, 0, 0}, mask[4] = {255, 255, 255, 0}, gw[4] = {0, 0, 0, 0}, dns[4] = {0, 0, 0, 0}; };
  NetReq req; uint32_t req_seq = 0, req_ms = 0;
  std::vector<uint8_t> last_net_reply;
  void set_net(const uint8_t ip[4], const uint8_t mask[4], const uint8_t gw[4], const uint8_t dns[4]) {
    if (!memcmp(ip, net_ip, 4) && !memcmp(mask, net_mask, 4) && !memcmp(gw, net_gw, 4) && !memcmp(dns, net_dns, 4)) return;
    char tail[4] = {(char) id_payload[3], (char) id_payload[4], (char) id_payload[5], (char) id_payload[6]};
    uint8_t m[6]; memcpy(m, mac_, 6);
    set_hello(m, tail, ip, mask, gw, dns);
    if (req_seq == 0) { memcpy(req.ip, ip, 4); memcpy(req.mask, mask, 4); memcpy(req.gw, gw, 4); memcpy(req.dns, dns, 4); }
  }
  std::vector<uint8_t> net_triple(bool zeros) const {
    static const uint8_t Z[4] = {0, 0, 0, 0};
    const uint8_t *a = zeros ? Z : net_ip, *b = zeros ? Z : net_mask, *c = zeros ? Z : net_gw;
    return {0x06, 0x02, 0x00, a[0], a[1], a[2], a[3], 0x06, 0x03, 0x00, b[0], b[1], b[2], b[3], 0x06, 0x04, 0x00, c[0], c[1], c[2], c[3]};
  }
  // Odpowiedz na pytanie sterownika o pola opisu (po jego starcie): wersja, MAC, 28, 2a, 1e, DHCP, IP, maska, brama, DNS, stan 0a.
  std::vector<uint8_t> describe() const {
    return {0x04, 0x15, 0x00, 0x03, 0x40,
            0x0a, 0x14, 0x00, mac_[0], mac_[1], mac_[2], mac_[3], mac_[4], mac_[5], 0x00, 0x00,
            0x06, 0x28, 0x00, 0x06, 0x00, 0x00, 0x00,
            0x06, 0x2a, 0x00, 0xf9, 0x01, 0x00, 0x00,
            0x03, 0x1e, 0x00, 0x01,
            0x03, 0x01, 0x00, (uint8_t) (req.dhcp ? 1 : 0),
            0x06, 0x02, 0x00, net_ip[0], net_ip[1], net_ip[2], net_ip[3],
            0x06, 0x03, 0x00, net_mask[0], net_mask[1], net_mask[2], net_mask[3],
            0x06, 0x04, 0x00, net_gw[0], net_gw[1], net_gw[2], net_gw[3],
            0x06, 0x05, 0x00, net_dns[0], net_dns[1], net_dns[2], net_dns[3],
            0x03, 0x0a, 0x00, 0x01};
  }
  uint32_t describe_requests = 0;
  void on_ctrl_bin(const std::vector<uint8_t> &d) {
    bool asked = false;
    for (size_t i = 0; i + 3 <= d.size();) {
      size_t len = d[i]; uint8_t tag = d[i + 1];
      if (len < 2 || i + 1 + len > d.size()) break;
      const uint8_t *v = d.data() + i + 3; size_t vl = len - 2;
      if (vl == 0 && (tag == 0x15 || tag == 0x14 || tag == 0x02)) asked = true;     // wpis bez wartosci = pytanie o pole
      if (tag == 0x01 && vl >= 1) {
        net_dhcp_flag = v[0] != 0; net_cfg_rx++; req.dhcp = net_dhcp_flag; req_seq++; req_ms = now_;
        if (net_dhcp_flag) link.queue(TYPE_BIN, net_triple(true));
        last_net_reply = net_triple(false); link.queue(TYPE_BIN, last_net_reply);
      } else if (tag >= 0x02 && tag <= 0x05 && vl >= 4) {
        net_cfg_rx++;      // adres wpisany recznie na sterowniku: zapamietujemy zadanie, wykonuje je aplikacja (LinkTask::net_poll)
        memcpy(tag == 0x02 ? req.ip : tag == 0x03 ? req.mask : tag == 0x04 ? req.gw : req.dns, v, 4); req_seq++; req_ms = now_;
      } else if (tag == 0x16 && vl >= 8 && v[0] == 0xff && v[7] == 0x7f) {
        time_requests++;
      } else if (tag == 0x0b) {
        // "Rejestracja" modulu: ST-505 odpowiada 03 0a 00 00, a po uzyskaniu kodu z chmury 03 0a 00 01 + 06 0c 00 <kod LE32>.
        // Olimex nie ma chmury: odsyla wlasny, lokalny kod (reg_code) - sterownik pokazuje go jak kod rejestracyjny.
        reg_requests++;
        if (reg_code != 0) {
          link.queue(TYPE_BIN, {0x03, 0x0a, 0x00, 0x00});
          link.queue(TYPE_BIN, {0x03, 0x0a, 0x00, 0x01, 0x06, 0x0c, 0x00, (uint8_t) reg_code, (uint8_t) (reg_code >> 8), (uint8_t) (reg_code >> 16), (uint8_t) (reg_code >> 24)});
        }
      }
      i += 1 + len;
    }
    if (asked) { describe_requests++; link.queue(TYPE_BIN, describe()); }
  }
  uint32_t hellos_sent = 0;
  std::deque<Msg> inbox;     // wiadomosci sterownika dla aplikacji

  // Wolac dla kazdej poprawnej ramki sterownika; now = czas w ms. Zwraca ramke do wyslania.
  std::vector<uint8_t> on_frame(const uint8_t *f, size_t n, uint32_t now) {
    now_ = now;
    if (Slave::is_probe(f, n)) {       // sterownik nie ma polaczenia z modulem - zaczynamy od powitania
      started_ = true; last_id_ = now; last_ack_ = now - ack_spacing_ms; acks_due_ = 0; hellos_sent++;
      return link.restart(hello_cfg);
    }
    if (Slave::is_discovery(f, n)) {   // sterownik wlasnie wystartowal i szuka modulu
      started_ = true; last_id_ = now; last_ack_ = now - ack_spacing_ms; acks_due_ = 0;
      return link.discovery_reply();
    }
    if (!started_) { started_ = true; last_id_ = now; last_ack_ = now - ack_spacing_ms; }
    if (send_id && now - last_id_ >= id_period_ms) { link.queue(TYPE_BIN, id_payload); last_id_ += id_period_ms; if (now - last_id_ >= id_period_ms) last_id_ = now; ids_sent++; }
    ack_if_due_();
    if (!link.on_rx) link.on_rx = [this]() { drain_(); };
    auto r = link.on_frame(f, n);
    drain_();
    return r;
  }
 private:
  void ack_if_due_() {
    if (send_acks && acks_due_ > 0 && now_ - last_ack_ >= ack_spacing_ms) {
      link.queue(TYPE_BIN, {0x03, 0x1e, 0x00, 0x01}); acks_due_--; last_ack_ = now_; acks_sent++;
    }
  }
  void drain_() {
    Msg m;
    while (link.pop_received(m)) {
      if (m.type == TYPE_TEXT) { acks_due_++; ack_if_due_(); }      // pierwsze potwierdzenie idzie od razu, w tej samej ramce (nagranie startu)
      else if (m.type == TYPE_BIN) on_ctrl_bin(m.data);
      inbox.push_back(m); if (inbox.size() > 32) inbox.pop_front();
    }
  }
  bool started_ = false; uint32_t last_id_ = 0, last_ack_ = 0; int acks_due_ = 0; uint8_t mac_[6] = {0, 0, 0, 0, 0, 0}; uint32_t now_ = 0;
};

}  // namespace techlink
