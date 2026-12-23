# RS port protocol of the TECH L-7 controller (ST-505 internet module) — specification

Status: 2026-12-23. Controller L-7 v3.0.5, module ST-505 (board ST-509_1_B, "module version 4.0.3").
This document contains only findings confirmed by measurement on a single installation (reverse engineering of the
author's own device, for local reading and control). Polish version: [protokol.pl.md](protokol.pl.md).

Confidence marks: **[C]** confirmed on recordings (sample counts in the text), **[H]** hypothesis, **[?]** unknown.

Basis: about 7 hours of recordings of both lines (422,416 frames, 0 unrecognised), about 510 changes sent from the
vendor cloud in six test rounds, and a capture of the module's network traffic.

No warranty. See the disclaimer in the [README](../README.md).

---

## 1. Physical layer

| Property | Value | Confidence |
|---|---|---|
| Connector | RJ12 between the L-7 strip and the module | [C] |
| Line B2 | controller → module, about 3.3 V | [C] |
| Line B3 | module → controller, about 7.5–8.2 V (pull-up on the controller side) | [C] |
| T1, B1 | +12 V | [C] |
| T2, T3 | about 0.8 V above the minus of the module's electrolytic capacitor — **not a hard module ground** | [C] measured, meaning [?] |
| Signalling | 9600 baud, 8N1, **inverted polarity** (idle = low) | [C] |
| Without the controller | all module pins at 0 V (the levels come from the controller) | [C] |

Pin names follow the rows of solder pads of the module's J4 socket (top row T1–T3, bottom row B1–B3).

A plain UART without inversion cannot read these lines at any baud rate or parity (checked: 280 configurations on
each line). This is neither RS-485 nor the SBUS protocol used by TECH room regulators.

### 1.1. Listening tap (Stage A, built)
- B2 → 1 kΩ → GPIO32 (receive with software inversion).
- B3 → 10 kΩ → node → 5.1 kΩ → ground; node → GPIO33.
- Olimex ground: the minus of the electrolytic capacitor on the module (the RJ12 plug has no pin at the module's
  ground potential).
- The +12 V from RJ12 must never be connected to the Olimex board.

### 1.2. Known physical-layer problems
- **Windows with no B3 reception [C].** When the controller is in the "comfort" work mode or has pump anti-stop = 1
  (many outputs switched on), the Olimex receives no module frame for 0.5–10 s, although the module is transmitting
  (the controller acknowledges its bytes). 21 windows in 6 h, repeatable in three rounds. B2 is received without loss.
  Single B3 frames are also lost at the moment a zone starts heating (an output switching on). Cause [H]: the B3 level
  dropping below the ESP32 input threshold through the ×0.34 divider, or the controller potential shifting relative to
  the module/Olimex ground. To be settled by measurement.
- **Reference point in Stage B [?].** Once the module is removed, the capacitor minus is gone. It is not known what
  the controller references B2 and B3 to; a reference on the controller side has to be found.

### 1.3. Parser robustness (found 2026-12-23)
A frame parser that only checks the CRC of its whole buffer loses synchronisation after a single corrupted or truncated
frame: later good frames are appended to the damaged one and the CRC never matches. Measured on real traffic: an average
of 3,100 of 6,000 frames lost after one bad byte. The header `02 26 FF F4` never occurs inside a valid frame (checked on
100,000 frames), so a parser must restart on it; this cuts the loss to 1–2 frames. The "windows with no B3 reception"
above are most likely this bug rather than a long loss of signal (to be confirmed).

---

## 2. Frame

```
02 26 FF F4 | address 3B | header | address2 2B | length 2B BE | payload | zero padding | 02 18 | CRC16 2B BE
```

| Field | Controller (B2) | Module (B3) |
|---|---|---|
| address | `04 00 00` | `17 88 00` |
| address2 | `17 88` | `04 00` |

- `FF F4` — constant (in the older TECH protocol: the Ethernet module address).
- **CRC16-MCRF4XX**: initial value 0xFFFF, reflected polynomial 0x8408, no final XOR; computed over the frame
  without `02 18`; stored big-endian. [C] 422,416 frames.
- The length counts the payload only; the payload is zero-padded to a multiple of 4 bytes.
- The sequence `02 18` can occur inside data — the end of a frame is recognised by a matching CRC.

### 2.1. Header (three forms)
| Name | Bytes | Meaning |
|---|---|---|
| plain | `06 04 00 00 00 FF FF 00 00` | nothing to acknowledge |
| acknowledge | `06 04 LL LL FL FF FF 00 00` | `LL LL` = count of received bytes (BE), `FL` = flag: `01` part received, `03` complete |
| accept | `04 02 01 FF FF` | accepts the message announced by the other side |

### 2.2. Payload (four forms)
| Name | Bytes | Meaning |
|---|---|---|
| IDLE | `03 02` | nothing to send |
| ANNOUNCE | `01 01 00 00 00 TT LL LL` | announces a message of type `TT` and length `LL LL` (BE) |
| DATA | `03 01` + up to 134 bytes | message fragment |
| END | `03 01` (no data) | end of message |

Type `49` = ASCII text in angle brackets `<...>`, type `50` = binary data.

Example of a controller idle frame:
`02 26 FF F4 04 00 00 06 04 00 00 00 FF FF 00 00 17 88 00 02 03 02 00 00 02 18 <CRC>`

---

## 3. Link layer

- **The controller polls, the module answers.** The controller sends a frame every 67 ms (66–68), about 15 per
  second, even when it has nothing to pass on. Every controller frame is followed by exactly one module frame. [C]
- The module answers 2.8–4.5 ms after the end of the controller frame (5.8 ms at most). [C]
- Not measured: how long the controller waits for an answer and what it does when there is none. [?]

### 3.1. Message transfer (identical in both directions)
```
sender:   ANNOUNCE (type, length)         receiver: "accept" header
sender:   DATA (≤134 B)                   receiver: acknowledge, flag 01 (part) or 03 (complete)
          ... more DATA until complete ...
sender:   END                             receiver: plain frame
```
- The counter in the acknowledge grows across all fragments of a message.
- The sender sends END only after an acknowledge with flag 03.
- Messages in both directions can interleave: a single frame can carry a header about the message being received
  (accept, acknowledge) and a payload of the message being sent (ANNOUNCE, DATA, END).
- 66 different exchange patterns occurred in the recordings; all of them are built from these two blocks. [C]

### 3.2. Model verification
The module automaton (`tools/tech_link_sim.py`, `firmware/tech_link.h`) reproduced **160,239 of 160,269** module
replies byte for byte on a 6-hour recording; the 30 differences lie in the windows of lost B3 reception (1.2).

---

## 4. Messages the module sends on its own

| Message | Type | Content | When | Confidence |
|---|---|---|---|---|
| Acknowledgement | 50 | `03 1E 00 01` | after every text message from the controller | [C] |
| Identifier | 50 | `06 2B 00` + 4 ASCII characters | every 10 s (9.8–10.2) | [C] |
| Time | 50 | `0A 16 00` + 4 B LE + `00 00 00 00` | every hour | [C] |

- **Identifier**: the last four characters of the module ID (the same string ends every packet the module sends to
  the cloud, in clear text). Whether the controller checks it — [?].
- **Time**: local time stored as epoch seconds (UTC + zone offset). Changing the time zone in the vendor portal does
  not affect this frame. [C]

### 4.1. Critical mechanism: the acknowledgement gates the controller
- The controller **does not send its next message** until the module acknowledges the previous one with
  `03 1E 00 01`. Checked on all 1,433 controller text messages: for 1,416 the next event is the acknowledgement; the
  remaining 17 fall on moments when B3 reception was dropping frames (1.2), i.e. the acknowledgement was sent but not
  recorded. Smallest gap between acknowledgements: 4.29 s. [C]
- The module sends the acknowledgement at the moment it forwards the message to the cloud (748 of 760
  acknowledgements coincide with a packet to the cloud, median 35 ms) and no more often than about every 4.5 s.
  Effect: the controller hands over at most one message per 4.5 s. [C]
- The controller's binary message (`03 01 00 00`) is not acknowledged by the module. [C] 1 sample
- A module replacement that sends no acknowledgements will most likely get one message and nothing more. [H]
- Not measured: after what time the controller retries or drops an unacknowledged message. [?]

### 4.2. Link start-up (recorded during a module restart) [C] 1 start
**The controller without a module** stops polling every 67 ms and sends a short probe every **3.0 s** (13 frames,
gaps 3001–3009 ms): `02 26 FF F4 04 00 00 06 17 88 00 02 03 02 00 00` + `02 18` + CRC.

**Hello** (reproduced by the automaton byte for byte, 54/54 exchanges):
1. Module: `02 26 FF F4 04 00 00 08 01 01 00 00 00 01 00 01` — announce of a message of type `01` and length 1, with
   address `04 00 00` and no header. In the recording, 291 ms after a probe.
2. Controller: a normal frame with the accept header. Module: DATA = one byte `00`. Controller: acknowledge. Module: END.
3. Module: a binary message (type 50, 88 bytes) with the **module description** — a list of fields
   `[length][tag][00][value]`.
4. Controller after 0.3 s: `<INIT|6|1|>`, then on its own (no `<PW>`) the full dump. The first `MI`, `LISTWY` and `SU`
   messages carry the flag `|1|` instead of `|0|`.
5. Module after about 4 s: the time field with the current time; the identifier every 10 s from the start.

| Description field | Value | Meaning |
|---|---|---|
| `04 15 00 03 40` | `03 40` | module version 4.0.3 (shown by the controller) |
| `0A 14 00` + 6 B + `00 00` | MAC address | |
| `06 28 00 06 00 00 00` | 6 | [?] |
| `0A 16 00` + 8 B | time (zeros at start) | same field as the hourly time frame |
| `06 2A 00 F9 01 00 00` | 505 | model ST-505 |
| `03 1E 00 01` | 1 | same field as the acknowledgement |
| `06 2B 00` + 4 characters | identifier tail | same as the 10 s frame |
| `03 01 00 00` | 0 | same as the controller's binary message from the "Internet module" menu [?] |
| `06 02 00`, `06 03 00`, `06 04 00`, `06 05 00` + 4 B | module IP, mask, gateway, DNS | |
| `03 0A 00 01` | 1 | [?] |

All binary messages are therefore fields of the same list; the periodic frames of section 4 are single fields.
Not known: whether the hello must come about 290 ms after a probe, and whether the controller checks version and model. [?]

---

## 5. Controller messages (B2)

All text messages have the form `<KIND|version|flag|record|record|...>`, record fields separated by commas.
Temperatures are always ×10 (217 = 21.7 °C).

| Message | When |
|---|---|
| `<LISTWY|1.0.0|0|...>` | zone state change (0.1 °C step), reply to a command, dump after synchronisation |
| `<MI|1.0.0|0|...>` | change of a menu item or of its availability, dump |
| `<SU|1.0.0|0|...>` | output state change, dump (version) |
| `<INIT|6|1|>` | start of the dump after `<PW>` |
| binary `03 01 00 00` | once, when entering "Internet module" in the controller's menu; meaning [?] |

### 5.1. `LISTWY` records
| Type | Layout | Meaning |
|---|---|---|
| 100 | `99,0,100` | root (the strip) |
| 101 | `zoneId,99,101,nr,TEMP,SETPOINT,STATE,OFF,-2,-2,0,1,0` | zone |
| 102 | `modeId,zoneId,102,mode,time,setpoint,index` | zone mode |
| 103 | `schedId,zoneId|99,103,index|-2,mask,...` (25 fields) | schedule (local: parent = zone, index −2; global: parent 99, index 0–4) |
| 105 | `zoneId+3,zoneId,105,0,0,1,-1,-2000,-1,-1,0` | object attached to a zone, probably an additional sensor; fields [?] |
| 108 | `98,0,108,1,0,0,N^1004` | controller work mode N |
| 200 | `zoneId+1,zoneId,200,NAME_HEX,icon` | zone name (UTF-8 in hex) and icon |

**Record 101:**
- `TEMP` = −2000 → zone without a sensor.
- `SETPOINT` = the temperature in force at that moment (from the mode, the schedule, or the controller work mode).
- `STATE` — bit mask: 1 = zone calls for heat (relay), 8 = controller in cooling mode, 16 = zone heating disabled in
  the menu.
- `OFF`: 0 = zone on, −1 = off, −2 = transient right after switching on.

**Record 102:** mode 1 = local schedule, 2 = global schedule (index 0–4), 3 = constant temperature, 4 = time-limited.
`time`: in time-limited mode the remaining minutes (decreases every minute); otherwise 6100 (no limit) or
transiently 0 right after a command.

### 5.2. `MI` records (menu)
Layout: `id,parent,type,access,txtId,?,?,...`. The `access` field (0/1) tells whether the item is active.

| Type | Kind | Further fields |
|---|---|---|
| 0 | group | — |
| 1, 2, 3 | number | value, min, max, default, unit |
| 10 | on/off | value, default |
| 11 | list choice | value, default, pairs (txtId, value) |
| 111 | choice (work mode) | as 11 |
| 20 | dialog (action) | — do not trigger |
| 30 | item 1554, 21 fields | layout [?] |

### 5.3. `SU` records
| Id | Type | Example | Meaning |
|---|---|---|---|
| 1154 | 50 | `1154,0,50,1,3.0.5,873,29,6,"L-7",XXXXXXXX` | controller version and name; last field [?] |
| 1000 | 11 | `1000,0,11,1,S,1736,5` | voltage-free contact, S = 0/1 |
| 1002 | 11 | `1002,0,11,1,S,3089,17` | pump, S = 0/1 |
| 1001 | 1 | `1001,0,1,0,0,795,-2000,-1,-1,1` | sensor without a reading; meaning [?] |
| 1003 | 24 | `1003,0,24,0,...,-1,1^30194` | [?] |

---

### 5.4. Binary fields sent by the controller and the "Internet module" menu [C] 1 filmed session

The controller also sends binary messages (type `50`) — the same `[length][tag][00][value]` fields the module uses to describe itself at start-up (4.2). The module does not acknowledge them with `03 1e`.

| Field (controller → module) | When | Module reaction |
|---|---|---|
| `03 01 00 01` | DHCP ticked in the controller menu | `06 02 00`+IP, `06 03 00`+mask, `06 04 00`+gateway: first all zeros, then the real values once an address is obtained |
| `03 01 00 00` | DHCP unticked | the 02/03/04 triple with the current addresses, immediately |
| `06 02 00`+IP, `06 03 00`+mask, `06 04 00`+gateway, `06 05 00`+DNS | a manually entered address confirmed (one field per message) | no reply; the module changes its address |
| `03 0b 00 01` | module "Registration" → YES | `03 0a 00 00`, then ~0.2 s later `03 0a 00 01` + `06 0c 00`+code (LE32) — the number shown on screen as the registration code; the code comes from the cloud |
| `0a 16 00 ff ff ff ff ff ff ff 7f` | "Automatic" enabled in the time settings | no reply within 10 min [H: time request] |

The module version, MAC and IP shown in the controller menu come from the module description (tags `15`, `14`, `02`). The ST-505 reports `03 01 00 00` in its description even when it runs on DHCP.

### 5.5. Other devices on the same bus: frame bytes 3–4 are an address [C for the valve, H for the rest]

A frame starts with `02 26` and the next two bytes select the device: `FF F4` — the internet module (everything else in this document), `FF E4` — the control panel, and when a mixing valve with address 12345 was being registered the controller sent `02 26 30 39 …` (0x3039 = 12345).

**Controller cold start** [C] (power cycled, module connected): about 4 s after power-up the controller sends the discovery frame `02 26 ff f4 17 88 00 00` and the module answers `02 26 ff f4 17 88 00 06` (both with the `02 18` + CRC trailer). The controller then opens the link itself — its first announcement has no header (`… 04 00 00 00 17 88 00 08 …`) — and sends a type `01` message of 512 zero bytes, followed by a binary message asking for fields (entries without a value: `01 02 03 04 05 0a 14 15 1e 2a 28 34 3b 37`, plus a time request). The module replies with a 70-byte description: fields `15, 14, 28, 2a, 1e, 01, 02, 03, 04, 05, 0a` (no `16`, no `2b`). The controller then sends `<INIT|6|1|>` and, without being asked, the full dump (`LISTWY`, `SU`, `MI`), gated by acknowledgements. The first dump carries zone temperatures of `-2000` (not measured yet). The control-panel search frame has the same layout with address `FF E4`, so a panel most likely answers `02 26 ff e4 17 88 00 06` [H].

- **Control panel enabled** [C]: every 6.0 s the controller sends `02 26 ff e4 17 88 00 00` (8 bytes plus the `02 18` + CRC trailer) and does not poll the module for 3.1 s after each one. This goes on for as long as the option is enabled; after about 3 minutes the controller shows the alarm "No communication — Control panel". A module message interrupted by such a pause is sent again.
- **Valve registration** [C] once: an 80-byte frame `02 26 30 39` + a list of `[identifier 2 B][00 00]` quads, then 9.1 s without polling the module and the message "Operation failed" (there is no valve).

A module replacement must reject these frames, resynchronise on the next `02 26 ff f4` and **must not treat a pause of a few seconds as a lost link** (no full-dump request `<PW>`).

## 6. Module commands (B3)

### 6.1. Identifiers (the installation studied, 5 zones with sensors)
| Zone | nr | zone id | name id | mode id | local schedule id | menu from |
|---|---|---|---|---|---|---|
| Zone 1 | 0 | 1109 | 1110 | 1111 | 1113 | 1005 |
| Zone 2 | 1 | 1114 | 1115 | 1116 | 1118 | 1017 |
| Zone 3 | 2 | 1119 | 1120 | 1121 | 1123 | 1029 |
| Zone 4 | 3 | 1124 | 1125 | 1126 | 1128 | 1041 |
| Zone 5 | 4 | 1129 | 1130 | 1131 | 1133 | 1053 |

Rule: name = zone + 1, mode = zone + 2, local schedule = zone + 4, next zone every 5; zone menu items every 12.
Zones 6–8 (1134, 1139, 1144) exist in the controller without sensors. Global schedules 1–5 have ids 1149–1153
(index 0–4).

### 6.2. Command list
| Function | Command | Controller reply |
|---|---|---|
| Constant temperature | `<X|1.2.13|modeId,3,0,T,0>` | 102, usually 101, then `MI` of the "constant temperature" item |
| Time-limited mode, N minutes | `<X|1.2.13|modeId,4,N,T,0>` | 102 with a minute counter |
| Local schedule | `<X|1.2.13|schedId,mask,…20 fields…|modeId,1,0,0,0>` | 101, 102, 103, `MI` of the schedule choice |
| Global schedule k | `<X|1.2.13|1149+k,mask,…|modeId,2,0,0,k>` | as above |
| Zone off / on | `<X|1.2.13|zoneId,-1>` / `,-2>` | 101 (OFF field) + `MI` of the zone group |
| Name and icon | `<X|1.2.13|nameId,HEX,icon>` | record 200 |
| Menu item | `<X|0.0.1|id,value>` | `MI` with the new value after about 0.2 s |
| Full synchronisation | `<PW>` | `<INIT|6|1|>`, then about 25 messages (whole menu, zones, modes, schedules, names, version) — about 2 min |

- Several records can be joined with `|` in one command (two zones at once, one schedule in two zones). [C]
- Negative values are written with a sign (`<X|0.0.1|1027,-7>`).
- The controller replies after 0.15–0.39 s (median 0.19). [C] about 480 commands

### 6.3. Schedule (22 fields)
`id, mask, setback_A, (start, stop, temp)×3, setback_B, (start, stop, temp)×3`
- `mask` = days of set A: bit 0 Sunday, bit 1 Monday … bit 6 Saturday (62 = Mon–Fri, 126 = Mon–Sat, 127 = all,
  0 = none). Set B applies on the remaining days.
- `start`, `stop` — minutes from midnight; an unused interval = `6100,6100,200`.
- The schedule is executed by the controller; after a change it immediately recomputes the setpoint in force.
- A schedule with no intervals is accepted.

### 6.4. Menu items (N = zone number 1–5, base = 1005 + 12·(N−1))
| Id | Name | Values |
|---|---|---|
| 1004 | Controller work mode | 0 normal, 1 holiday, 2 economy, 3 comfort |
| base + 0 | Zone floor pump | 0/1 |
| base + 1 | Heating: enabled | 0/1 |
| base + 2 | Heating: schedule choice | −1 local, 0–4 global |
| base + 3 | Heating: constant temperature | 50–350 |
| base + 4, 5, 6 | Cooling: enabled, schedule choice, constant temperature | as heating; available only when 1107 ≠ 0 |
| base + 7, 8, 9 | Comfort, economy, holiday temperature | 50–350 |
| base + 10 | Sensor calibration | −100…100 |
| base + 11 | Hysteresis | 1–50 |
| 1101, 1102 | Delay: voltage-free contact, pump | 0–600 s |
| 1103 | Pump anti-stop (reveals 1104–1106) | 0/1 |
| 1107 | Heating / cooling | 0 heating, 1 cooling, 2 automatic |
| 1108, 1532, 1540, 1556 | dialogs: factory settings, valve | **do not send** (irreversible) |
| 15xx | mixing valve | not tested (no valve installed) |

Every item visible in the vendor cloud was changed and restored at least once.

---

## 7. Behaviours a module replacement must know about

1. **Acknowledgement `03 1E 00 01`** after every text message — without it the controller goes silent (4.1).
2. **Setpoint while the work mode is economy / comfort / holiday.** The controller stores the setpoint, but records
   101 and 102 keep showing the work-mode temperature. The only confirmation of the write is the `MI` of the
   "constant temperature" item. The setpoint takes effect after returning to normal mode. [C] 3 samples
3. **Setpoint confirmation.** Record 102 always arrives; record 101 only when something changed in the zone (it is
   absent when the same value is sent again).
4. **Time-limited mode with 0 minutes** = immediate return to the constant setpoint. Accepted: 1, 15, 1440 minutes.
5. **Ranges are checked by the cloud; whether the controller checks them is unknown.** No out-of-range value ever
   reached the RS link (the cloud rejects them). A replacement must enforce the ranges from the `MI` record (min,
   max); the controller's reaction to a bad value is [?].
6. **Changing the work mode** (1004) triggers a dump of all eight zones with the new setpoint and a record 108.
7. **Switching heating/cooling** (1107) changes access to the zone menu groups; in cooling, bit 8 is set in `STATE`.
8. **Assigning a global schedule** also changes the zone's "schedule choice" menu item.
9. **A setpoint sent to a switched-off zone** is accepted and remembered.
10. **Writing the same value** to a menu item is executed and confirmed normally (no duplicate filtering).
11. **Zone names are stored by the controller**; any UTF-8, checked up to 36 characters, the characters `,|<>` are safe.
12. **A setpoint change can switch the voltage-free contact** — `SU 1000` arrives right after the zone record.
13. **Synchronisation from the cloud** is allowed once per 15 minutes (a cloud limit, not a controller limit).

---

- **Fast changes are coalesced** [C]: the controller sends one message per ~4.5 s and always the current state; of five work-mode changes within 10 s, two were sent.
- **Manual mode is not reported** [C]: switching valves, the contact and the pump by hand in the controller menu changes no record on RS.
- **Confirming without a change still sends the record** [C] (contact and pump delays).

- **Work mode `1004`** [C]: 0 normal, 1 holiday, 2 economy, 3 comfort; **heating/cooling `1107`**: 0 heating, 1 cooling, 2 automatic (in cooling, field 6 of the 101 records = 8).
- **Pump anti-stop** [C]: enabling it starts the pump at once and this is reported (`SU 1002`).

## 8. The module's cloud channel (for completeness — cannot be reproduced)

- The module connects to the vendor server on TCP port 2000 every 5 s, with a new TCP connection each time.
- Packet: N blocks of 16 bytes of ciphertext + 2 bytes + `7E` + 24 characters of the module ID in clear text.
- A 128-bit block cipher in ECB mode (constant first block of the server reply), consistent with AES-128; the key
  sits in the module's protected memory — unknown.
- A packet from the cloud = the RS command + a 6-byte header, padded to 16. Each of the 262 commands on B3 was
  preceded by a packet from the cloud (median 0.07 s). The command delay of 0.1–5.2 s comes from the 5 s polling.
- A 74-byte packet from the cloud about every 47 s has no effect on RS; port 80 traffic is unrelated to RS.
- The module's local web page only serves network configuration and registration.

Conclusion: a replacement board cannot impersonate the module towards the cloud. The cloud can only be kept in a
man-in-the-middle arrangement (the board between the controller and the original module).

---

## 9. What is not known

| No. | Question | How to settle it |
|---|---|---|
| 1 | Link start-up after powering the **controller** (start-up after a module restart is described in 4.2) | manual power-cycle tests |
| 2 | Controller behaviour with no module replies and no acknowledgements (timing, retries, alarm) | unplugging the module, Stage B |
| 3 | Whether the controller checks the 4-character module identifier | Stage B (different value / omitted) |
| 4 | Controller reaction to an out-of-range value | Stage B (transmitting from the board) |
| 5 | Voltage reference once the module is removed; cause of the windows without B3 reception | multimeter measurements |
| 6 | Meaning of: record 105, `MI` type 30 (1554), `SU` 1001 and 1003, binary `03 01 00 00`, last field of `SU 1154` | controller menu, manual tests |
| 7 | Module registration, the "Internet module" menu on the controller, alarms | manual tests |
| 8 | Menu dialogs (factory settings, valve) and the mixing valve | deliberately not tested |

---

## 10. Tools and firmware (in this repository)

| File | Purpose |
|---|---|
| `tools/e2e_census.py` | full census of frames, messages, records and sequences in a log |
| `tools/e2e_msgs.py` | reassembly of messages from fragments |
| `tools/tech_link_sim.py` | module link automaton, byte-for-byte verification against a recording |
| `tools/e2e_analyze.py`, `tools/tech_rs_local.py` | log loading, framing, CRC |
| `firmware/tech_rs.h` | parser and command builders |
| `firmware/tech_link.h`, `firmware/tech_link_task.h` | link layer and module emulation (Stage B) |
| `firmware/gen_yaml.py` | ESPHome config generator: `tech-l7.yaml` (listening, Stage A), `--etap-b` → `tech-l7b.yaml` |

The Stage B firmware (acknowledgements, identifier, time from SNTP, `<PW>` after start, restart after controller
silence, debug mode over USB and over the network on port 6638) compiles, but **has never been flashed or tested on
hardware**. Raw recordings are not part of the repository (they contain installation data).
