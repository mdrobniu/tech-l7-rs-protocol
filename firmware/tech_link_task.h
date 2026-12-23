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
    mtx_ = xSemaphoreCreateMutex();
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
  static void run_(void *p) { ((LinkTask *) p)->run(); }
  void lock() { xSemaphoreTake(mtx_, portMAX_DELAY); }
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
      if (n < 20 || buf[n - 4] != 0x02 || buf[n - 3] != 0x18 || (n % 4) != 0) continue;
      uint16_t crc = crc16(buf.data(), n - 4);
      if (crc != (uint16_t) ((buf[n - 2] << 8) | buf[n - 1])) continue;      // 02 18 w srodku danych - czytamy dalej
      uint32_t t_end = micros();
      last_ok_ms_ = millis();
      lock();
      uint32_t now_ms = millis();
      if (st_.frames && now_ms - st_.last_frame_ms > 1500) {     // sterownik milczal (restart, wyjety kabel): zaczynamy od nowa
        emu_.link.abort_tx(); st_.link_restarts++; live_frames_ = 0; if (enabled_) need_sync_ = true;
      }
      if (Slave::is_probe(buf.data(), n - 4)) need_sync_ = false;   // po powitaniu sterownik sam wysyla INIT i pelny zrzut - <PW> zbedne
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
  HardwareSerial *ser_ = nullptr; SemaphoreHandle_t mtx_ = nullptr; ModuleEmu emu_; LinkStats st_;
  volatile bool enabled_ = false, need_sync_ = false; uint32_t delay_ms_ = 3, live_frames_ = 0;
};

inline LinkTask &link_task() { static LinkTask t; return t; }

}  // namespace techlink
