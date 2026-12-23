// Etap B: Olimex ZAMIAST modulu. Osobne zadanie FreeRTOS obsluguje port RS (odbior B2, nadawanie B3)
// i odpowiada sterownikowi w kilka ms - petla ESPHome (16-20 ms) jest na to za wolna.
// Wymaga frameworka Arduino. Nie uzywac razem z blokami uart: dla tych samych pinow.
// UWAGA: wlaczac TYLKO przy wyjetym module ST-505 (dwa nadajniki na B3 = kolizja).
#pragma once
#include <Arduino.h>
#include <HardwareSerial.h>
#include <freertos/FreeRTOS.h>
#include <freertos/semphr.h>
#include <freertos/task.h>
#include <esp_netif.h>
#include <ping/ping_sock.h>
#include <nvs.h>
#include "tech_link.h"

namespace techlink {

// Ramka do podgladu (tryb debug): line 2 = odebrana od sterownika (B2), 3 = nasza odpowiedz (B3); bez koncowki 02 18 CRC
struct DbgFrame { uint8_t line; uint32_t us; std::vector<uint8_t> f; };

struct LinkStats { uint32_t frames = 0, crc_bad = 0, replies = 0, last_frame_ms = 0, max_reply_us = 0, dbg_dropped = 0, times_sent = 0, syncs_sent = 0, resyncs = 0, uart_reinits = 0, link_restarts = 0; };

class LinkTask {
 public:
  // reply_delay_ms: modul odpowiada 2,8-4,5 ms po koncu ramki sterownika; trzymamy sie tego okna.
  void begin(int rx_pin, int tx_pin, int uart_num = 1, uint32_t reply_delay_ms = 3) {
    delay_ms_ = reply_delay_ms;
    if (!mtx_) mtx_ = xSemaphoreCreateMutex();
    ser_ = new HardwareSerial(uart_num);
    rx_pin_ = rx_pin; tx_pin_ = tx_pin;
    if (emu_.hello_cfg.empty()) {     // opis modulu wysylany sterownikowi po powitaniu (wersja, MAC, model, identyfikator, siec)
      uint64_t m = ESP.getEfuseMac(); uint8_t mac[6]; for (int i = 0; i < 6; i++) mac[i] = (uint8_t) (m >> (8 * i));
      const uint8_t zero[4] = {0, 0, 0, 0}, mask[4] = {255, 255, 255, 0};
      char tail[4] = {(char) emu_.id_payload[3], (char) emu_.id_payload[4], (char) emu_.id_payload[5], (char) emu_.id_payload[6]};
      emu_.set_hello(mac, tail, zero, mask, zero, zero);
    }
    open_uart();
    xTaskCreatePinnedToCore(&LinkTask::run_, "techlink", 6144, this, 18, nullptr, 1);
  }
  // false = tylko nasluch, nic nie nadaje. Po wlaczeniu (i po kazdym powrocie sterownika po ciszy) wysylamy <PW>,
  // czyli prosbe o pelny zrzut stanu - tak samo, jak robi to chmura przy "synchronizacji".
  void set_enabled(bool on) { if (on && !enabled_) need_sync_ = true; enabled_ = on; }
  // Ramka czasu modulu: 0a 16 00 + czas lokalny jako sekundy epoki (LE) + 4 zera; modul wysyla ja co godzine.
  void send_time(uint32_t local_epoch) {
    std::vector<uint8_t> v = {0x0a, 0x16, 0x00, (uint8_t) local_epoch, (uint8_t) (local_epoch >> 8), (uint8_t) (local_epoch >> 16), (uint8_t) (local_epoch >> 24), 0, 0, 0, 0};
    lock(); emu_.link.queue(TYPE_BIN, v); st_.times_sent++; unlock();
  }
  bool enabled() const { return enabled_; }
  // Lokalny kod "rejestracji": losowy, 5 cyfr, pamietany we flash. new_reg_code() losuje nowy (np. po podlaczeniu innej listwy).
  uint32_t reg_code() { lock(); uint32_t c = emu_.reg_code; unlock(); return c; }
  uint32_t reg_requests() { lock(); uint32_t c = emu_.reg_requests; unlock(); return c; }
  void load_reg_code() {
    nvs_handle_t h; uint32_t c = 0;
    if (nvs_open("technet", NVS_READONLY, &h) == ESP_OK) { nvs_get_u32(h, "regcode", &c); nvs_close(h); }
    if (c < 10000 || c > 99999) { new_reg_code(); return; }
    lock(); emu_.reg_code = c; unlock();
  }
  void new_reg_code() {
    uint32_t c = 10000 + esp_random() % 90000; nvs_handle_t h;
    if (nvs_open("technet", NVS_READWRITE, &h) == ESP_OK) { nvs_set_u32(h, "regcode", c); nvs_commit(h); nvs_close(h); }
    lock(); emu_.reg_code = c; unlock();
  }
  // true = sterownik poprosil o czas (wlaczenie "Automatyczny" w ustawieniach czasu) - aplikacja powinna wyslac send_time().
  bool take_time_request() { lock(); bool r = emu_.time_requests != treq_seen_; treq_seen_ = emu_.time_requests; unlock(); return r; }
  // ---------------- Siec Olimexa sterowana z menu "Modul internetowy" sterownika (praca samodzielna, Etap B) ----------------
  // Sterownik zaznacza DHCP -> Olimex wlacza DHCP. Sterownik podaje adres reczny -> Olimex sprawdza pingiem, czy adres jest
  // wolny, ustawia go, a potem sprawdza brame; gdy brama nie odpowiada, wraca do DHCP (zeby nie odciac sie od sieci).
  // Ustawienie jest pamietane we flash. Wolac net_poll() z petli glownej co ok. 1 s.
  bool net_follow = true;                 // false = tylko odpowiadaj sterownikowi, wlasnej sieci nie zmieniaj
  const char *net_status() const { return nstatus_; }
  void net_poll() {
    esp_netif_t *nif = esp_netif_get_handle_from_ifkey("ETH_DEF");
    if (nif == nullptr) return;
    if (!nboot_) {                        // po starcie: przywroc zapamietany adres reczny (ze sprawdzeniem bramy)
      nboot_ = true; ModuleEmu::NetReq r; nvs_handle_t h; uint8_t st = 0; size_t len = sizeof(r); bool have = false;
      if (nvs_open("technet", NVS_READONLY, &h) == ESP_OK) {
        have = nvs_get_u8(h, "static", &st) == ESP_OK && st == 1 && nvs_get_blob(h, "cfg", &r, &len) == ESP_OK && len == sizeof(r);
        nvs_close(h);
      }
      if (have && net_follow) { want_ = r; want_.dhcp = false; apply_static_(nif, want_); start_ping_(want_.gw, 5); nst_ = 2; nstatus_ = "adres reczny z pamieci - sprawdzam brame"; }
    }
    refresh_net_(nif);
    uint32_t seq, ms; ModuleEmu::NetReq r; lock(); seq = emu_.req_seq; ms = emu_.req_ms; r = emu_.req; unlock();
    switch (nst_) {
      case 0:
        if (!net_follow || seq == nseq_ || millis() - ms < 4000) break;      // 4 s: sterownik wysyla pola pojedynczo
        nseq_ = seq; want_ = r;
        if (want_.dhcp) { apply_dhcp_(nif); save_(false); nstatus_ = "DHCP (ze sterownika)"; break; }
        if (!memcmp(want_.ip, "\0\0\0\0", 4)) { nstatus_ = "adres reczny 0.0.0.0 - pominiety"; break; }
        if (!memcmp(want_.ip, cur_ip_, 4)) { apply_static_(nif, want_); start_ping_(want_.gw, 5); nst_ = 2; break; }
        start_ping_(want_.ip, 3); nst_ = 1; nstatus_ = "sprawdzam, czy adres jest wolny";
        break;
      case 1:
        if (!ping_done_) break;
        if (ping_rx_ > 0) { nstatus_ = "adres ze sterownika ZAJETY - nie ustawiony"; nst_ = 0; break; }
        apply_static_(nif, want_); start_ping_(want_.gw, 5); nst_ = 2; nstatus_ = "adres reczny - sprawdzam brame";
        break;
      case 2:
        if (!ping_done_) break;
        if (ping_rx_ > 0) { save_(true); nstatus_ = "adres reczny (ze sterownika)"; }
        else { apply_dhcp_(nif); save_(false); nstatus_ = "brama nie odpowiada - powrot do DHCP"; }
        nst_ = 0;
        break;
    }
  }
  void send_text(const std::string &t) { lock(); emu_.link.queue_text(t); unlock(); }
  bool pop(Msg &m) {
    lock(); bool ok = !emu_.inbox.empty(); if (ok) { m = emu_.inbox.front(); emu_.inbox.pop_front(); } unlock(); return ok;
  }
  void set_debug(bool on) { debug_ = on; }
  bool pop_debug(DbgFrame &d) {
    lock(); bool ok = !dbg_.empty(); if (ok) { d = std::move(dbg_.front()); dbg_.pop_front(); } unlock(); return ok;
  }
  LinkStats stats() { lock(); LinkStats s = st_; unlock(); return s; }
  ModuleEmu &emu() { return emu_; }                   // ustawienia (send_acks, send_id...) zmieniac przed begin()

 private:
  void open_uart() {
    ser_->setRxBufferSize(1024);
    ser_->begin(9600, SERIAL_8N1, rx_pin_, tx_pin_);
    ser_->setRxInvert(true);          // B2 ma odwrocona polaryzacje; TX odwraca tranzystor NPN
    ser_->setRxFIFOFull(1);           // przerwanie po kazdym bajcie - bez czekania na zapelnienie kolejki
    ser_->setRxTimeout(1);
  }
  void reinit_uart() { ser_->end(); open_uart(); }
  int rx_pin_ = -1, tx_pin_ = -1; uint32_t last_ok_ms_ = 0, last_reinit_ms_ = 0;
  volatile uint32_t rx_bytes_ = 0;      // wszystkie odebrane bajty (diagnostyka: 0 = brak sygnalu na wejsciu)
 public:
  uint32_t rx_bytes() const { return rx_bytes_; }
 private:
  static void run_(void *p) { ((LinkTask *) p)->run(); }
  void lock() { if (!mtx_) mtx_ = xSemaphoreCreateMutex(); xSemaphoreTake(mtx_, portMAX_DELAY); }     // interwaly ESPHome startuja przed begin()
  void unlock() { xSemaphoreGive(mtx_); }
  void run() {
    std::vector<uint8_t> buf; buf.reserve(256);
    for (;;) {
      int c = ser_->read();
      if (c < 0) {
        // 10 s bez poprawnej ramki (sterownik nadaje co 67 ms, a bez modulu sonde co 3 s): odbiornik mogl utknac po zakloceniu linii - uruchamiamy go od nowa
        uint32_t t = millis();
        if (t - last_ok_ms_ > 10000 && t - last_reinit_ms_ > 10000) {
          last_reinit_ms_ = t; buf.clear(); reinit_uart(); lock(); st_.uart_reinits++; unlock();
        }
        vTaskDelay(1); continue;
      }
      rx_bytes_++;
      buf.push_back((uint8_t) c);
      size_t n = buf.size();
      // naglowek 02 26 FF F4 w srodku bufora = poprzednia ramka uszkodzona; zaczynamy od niego (strata 1-2 ramek zamiast 1 s)
      if (n > 4 && buf[n - 4] == 0x02 && buf[n - 3] == 0x26 && buf[n - 2] == 0xFF && buf[n - 1] == 0xF4) {
        buf.erase(buf.begin(), buf.end() - 4); lock(); st_.resyncs++; unlock(); continue;
      }
      if (n == 1 && buf[0] != 0x02) { buf.clear(); continue; }
      if (n == 2 && buf[1] != 0x26) { buf.clear(); if (c == 0x02) buf.push_back(0x02); continue; }
      if (n > 400) { buf.clear(); continue; }
      // koniec ramki: ... 02 18 CRC_hi CRC_lo, przy czym dlugosc przed 02 18 jest wielokrotnoscia 4
      if (n < 12 || buf[n - 4] != 0x02 || buf[n - 3] != 0x18 || (n % 4) != 0) continue;     // 12 = ramka wykrywania po starcie sterownika
      uint16_t crc = crc16(buf.data(), n - 4);
      if (crc != (uint16_t) ((buf[n - 2] << 8) | buf[n - 1])) continue;      // 02 18 w srodku danych - czytamy dalej
      uint32_t t_end = micros();
      last_ok_ms_ = millis();
      lock();
      uint32_t now_ms = millis();
      if (st_.frames && now_ms - st_.last_frame_ms > 1500) {     // sterownik milczal: przerwana wiadomosc pojdzie od nowa
        emu_.link.abort_tx(); st_.link_restarts++;
        // Przy wlaczonym "Panelu kontrolnym" sterownik co 6 s przerywa odpytywanie na 3,1 s (ramka FF E4), a przy rejestracji
        // zaworu na 9 s - to nie jest utrata lacznosci. Pelny zrzut (<PW>) zamawiamy dopiero po dluzszej ciszy.
        if (now_ms - st_.last_frame_ms > 15000) { live_frames_ = 0; if (enabled_) need_sync_ = true; }
      }
      if (Slave::is_probe(buf.data(), n - 4) || Slave::is_discovery(buf.data(), n - 4)) need_sync_ = false;   // po powitaniu sterownik sam wysyla INIT i pelny zrzut - <PW> zbedne
      live_frames_++;
      if (enabled_ && need_sync_ && live_frames_ > 45) { emu_.link.queue_text("<PW>"); need_sync_ = false; st_.syncs_sent++; }
      st_.frames++; st_.last_frame_ms = now_ms;
      std::vector<uint8_t> r = emu_.on_frame(buf.data(), n - 4, millis());
      if (debug_) push_dbg(2, t_end, buf.data(), n - 4);
      unlock();
      buf.clear();
      if (!enabled_ || r.empty()) continue;
      vTaskDelay(pdMS_TO_TICKS(delay_ms_));
      if (ser_->available()) continue;                 // sterownik juz nadaje nastepna ramke - nie wchodzimy mu w slowo
      uint32_t t_tx = micros();
      ser_->write(r.data(), r.size());
      uint32_t d = t_tx - t_end;
      lock(); if (debug_) push_dbg(3, t_tx, r.data(), r.size() - 4); st_.replies++; if (d > st_.max_reply_us) st_.max_reply_us = d; unlock();
    }
  }
  void push_dbg(uint8_t line, uint32_t us, const uint8_t *p, size_t n) {   // wolac z zalozona blokada
    if (dbg_.size() >= 96) { dbg_.pop_front(); st_.dbg_dropped++; }
    dbg_.push_back({line, us, std::vector<uint8_t>(p, p + n)});
  }
  std::deque<DbgFrame> dbg_; volatile bool debug_ = false;
  // Adresy Ethernetu Olimexa -> opis modulu i odpowiedzi na menu "Modul internetowy" sterownika.
  void refresh_net_(esp_netif_t *nif) {
    esp_netif_ip_info_t ii; esp_netif_dns_info_t di;
    if (esp_netif_get_ip_info(nif, &ii) != ESP_OK || ii.ip.addr == 0) return;
    uint8_t ip[4], mask[4], gw[4], dns[4] = {0, 0, 0, 0};
    memcpy(ip, &ii.ip.addr, 4); memcpy(mask, &ii.netmask.addr, 4); memcpy(gw, &ii.gw.addr, 4);
    if (esp_netif_get_dns_info(nif, ESP_NETIF_DNS_MAIN, &di) == ESP_OK) memcpy(dns, &di.ip.u_addr.ip4.addr, 4);
    memcpy(cur_ip_, ip, 4);
    lock(); emu_.set_net(ip, mask, gw, dns); unlock();
  }
  void apply_dhcp_(esp_netif_t *nif) { esp_netif_dhcpc_stop(nif); esp_netif_dhcpc_start(nif); }
  void apply_static_(esp_netif_t *nif, const ModuleEmu::NetReq &r) {
    esp_netif_ip_info_t ii; memcpy(&ii.ip.addr, r.ip, 4); memcpy(&ii.netmask.addr, r.mask, 4); memcpy(&ii.gw.addr, r.gw, 4);
    esp_netif_dhcpc_stop(nif); esp_netif_set_ip_info(nif, &ii);
    esp_netif_dns_info_t di; memset(&di, 0, sizeof(di)); di.ip.type = ESP_IPADDR_TYPE_V4; memcpy(&di.ip.u_addr.ip4.addr, r.dns, 4);
    esp_netif_set_dns_info(nif, ESP_NETIF_DNS_MAIN, &di);
  }
  void save_(bool is_static) {
    nvs_handle_t h; if (nvs_open("technet", NVS_READWRITE, &h) != ESP_OK) return;
    nvs_set_u8(h, "static", is_static ? 1 : 0); if (is_static) nvs_set_blob(h, "cfg", &want_, sizeof(want_));
    nvs_commit(h); nvs_close(h);
  }
  static void ping_ok_(esp_ping_handle_t, void *a) { ((LinkTask *) a)->ping_rx_++; }
  static void ping_end_(esp_ping_handle_t, void *a) { ((LinkTask *) a)->ping_done_ = true; }
  void start_ping_(const uint8_t ip[4], int count) {
    if (ping_ != nullptr) { esp_ping_stop(ping_); esp_ping_delete_session(ping_); ping_ = nullptr; }
    ping_rx_ = 0; ping_done_ = false;
    esp_ping_config_t c = ESP_PING_DEFAULT_CONFIG();
    IP_ADDR4(&c.target_addr, ip[0], ip[1], ip[2], ip[3]);
    c.count = count; c.interval_ms = 700; c.timeout_ms = 600;
    esp_ping_callbacks_t cb; memset(&cb, 0, sizeof(cb)); cb.cb_args = this; cb.on_ping_success = &LinkTask::ping_ok_; cb.on_ping_end = &LinkTask::ping_end_;
    if (esp_ping_new_session(&c, &cb, &ping_) != ESP_OK || esp_ping_start(ping_) != ESP_OK) ping_done_ = true;   // brak pingu = traktuj jak brak odpowiedzi
  }
  uint32_t treq_seen_ = 0;
  int nst_ = 0; bool nboot_ = false; uint32_t nseq_ = 0; ModuleEmu::NetReq want_; uint8_t cur_ip_[4] = {0, 0, 0, 0};
  const char *nstatus_ = "bez zmian (jak w konfiguracji)"; esp_ping_handle_t ping_ = nullptr; volatile int ping_rx_ = 0; volatile bool ping_done_ = true;
  HardwareSerial *ser_ = nullptr; SemaphoreHandle_t mtx_ = nullptr; ModuleEmu emu_; LinkStats st_;
  volatile bool enabled_ = false, need_sync_ = false; uint32_t delay_ms_ = 3, live_frames_ = 0;
};

inline LinkTask &link_task() { static LinkTask t; return t; }

}  // namespace techlink
