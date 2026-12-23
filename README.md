# FireGuard — Sistem Pendeteksi Kebakaran Hutan Real-Time Berbasis IoT & LoRa

![PlatformIO](https://img.shields.io/badge/PlatformIO-ESP32-orange?logo=platformio&logoColor=white)
![C++](https://img.shields.io/badge/C%2B%2B-Arduino-00599C?logo=cplusplus&logoColor=white)
![LoRa](https://img.shields.io/badge/LoRa-SX1278%20433%20MHz-2E8B57?logo=wireless&logoColor=white)
![Firebase](https://img.shields.io/badge/Firebase-Realtime%20Database-FFCA28?logo=firebase&logoColor=black)
![HTML5](https://img.shields.io/badge/HTML5-Tailwind%20CSS%20%7C%20Chart.js-E34F26?logo=html5&logoColor=white)
![Blynk](https://img.shields.io/badge/Blynk-IoT%20Cloud-00B4D8?logo=blynk&logoColor=white)

Prototipe sistem deteksi dan peringatan dini kebakaran hutan **real-time** berbasis **ESP32** dan komunikasi nirkabel **LoRa 433 MHz** dengan arsitektur **dual-cloud** (Blynk IoT Cloud dan Firebase Realtime Database) serta web dashboard **FireGuard**.

Proyek ini dikembangkan untuk mata kuliah **Wireless & Mobile Computing (WMC)** — Program Studi Informatika, Fakultas Teknologi Informasi dan Sains Data, Universitas Sebelas Maret.

---

## Daftar Isi

- [Latar Belakang & Tujuan](#latar-belakang--tujuan)
- [Arsitektur Sistem & Alur Kerja](#arsitektur-sistem--alur-kerja)
- [Perangkat Keras & Skema Wiring](#perangkat-keras--skema-wiring)
- [Dokumentasi & Hasil Pengujian](#dokumentasi--hasil-pengujian)
- [Struktur Direktori](#struktur-direktori)
- [Instalasi, Konfigurasi & Menjalankan Proyek](#instalasi-konfigurasi--menjalankan-proyek)
- [Tim Pengembang](#tim-pengembang)

---

## Latar Belakang & Tujuan

Kebakaran hutan dan lahan menimbulkan kerusakan ekosistem, polusi udara, kerugian ekonomi, serta ancaman keselamatan jiwa. Metode pemantauan konvensional (patroli, menara pengawas, dan citra satelit) kerap terlambat mendeteksi titik api pada fase awal dan mahal secara infrastruktur. Kawasan hutan terpencil umumnya juga tidak memiliki jangkauan seluler/internet, sehingga dibutuhkan komunikasi nirkabel jarak jauh berdaya rendah (**LPWAN/LoRa**).

Paper acuan (Vijaya Laxmi dkk., 2026) sudah mendemonstrasikan transmisi peringatan kebakaran via LoRa ke platform Blynk, namun belum merinci threshold numerik, logika klasifikasi, parameter radio, basis data riwayat, maupun evaluasi jaringan kuantitatif. Proyek ini menjawab celah tersebut dengan:

1. **Fusi tiga sensor** di node transmitter: **DHT22** (suhu & kelembapan), **MQ-2** (gas/asap dengan perataan 8 sampel ADC dan pemanasan 20 detik), serta **Flame Sensor IR** (digital & analog).
2. **Logika klasifikasi deterministik 3 tingkat** (`FireLogic`): Aman, Waspada, dan Bahaya.
3. **Komunikasi LoRa 433 MHz** point-to-point antara Node Transmitter (`TX-01`) dan Gateway Receiver (`RX`) dengan paket ringkas ber-CRC, sync word privat, dan mekanisme **link timeout / fail-safe**.
4. **Alarm berlapis**: LCD 16x2 + buzzer dengan pola **Temporal-3 ISO 8201** di sisi lokal, aplikasi **Blynk IoT** (termasuk kendali *remote mute*), dan **Web Dashboard FireGuard** berbasis **Firebase Realtime Database** lengkap dengan riwayat insiden dan ekspor CSV.

---

## Arsitektur Sistem & Alur Kerja

Sistem mengadopsi arsitektur **empat lapisan**:

1. **Lapisan Sensor Lapangan (Node Transmitter / TX-01)** — ESP32 membaca DHT22, MQ-2, dan Flame Sensor secara berkala, mengevaluasi tingkat bahaya secara lokal di tepi (*edge evaluation*), menampilkan status pada LCD, menggerakkan buzzer, lalu memancarkan paket LoRa setiap **1 detik**.
2. **Lapisan Gateway (Node Receiver / RX)** — ESP32 menerima paket LoRa, membaca **RSSI**, memperbarui LCD & buzzer, mendeteksi **Link Timeout (5 detik)**, lalu meneruskan telemetri secara paralel ke cloud melalui Wi-Fi 2,4 GHz dengan *auto-reconnect* non-blocking tiap 10 detik.
3. **Lapisan Dual-Cloud** — sinkronisasi paralel ke:
   - **Blynk IoT Cloud** (6 virtual pin: level, suhu, kelembapan, gas ADC, status api, dan tombol *mute* V5).
   - **Firebase Realtime Database** (`/monitoring` untuk *live state* via HTTPS PATCH, dan `/logs` untuk *audit trail* insiden via HTTPS POST dengan throttling 15 detik).
4. **Lapisan Antarmuka Pengguna** — Aplikasi mobile Blynk dan Web Dashboard **FireGuard** (`monitoring/web/index.html`) + **Database Table Explorer** (`monitoring/database/table-viewer.html`).

### Diagram Alur Sistem

```mermaid
flowchart LR
    subgraph TX["Node Transmitter (TX-01)"]
        DHT["DHT22<br/>Suhu & Kelembapan"] --> MCU_TX["ESP32 TX<br/>FireLogic"]
        MQ2["MQ-2<br/>Gas/Asap (ADC)"] --> MCU_TX
        FLAME["Flame Sensor<br/>IR (DO & AO)"] --> MCU_TX
        MCU_TX --> LCD_TX["LCD 16x2 + Buzzer"]
        MCU_TX --> LORA_TX["LoRa SX1278<br/>433 MHz"]
    end

    subgraph RX["Gateway Receiver (RX)"]
        LORA_RX["LoRa SX1278<br/>433 MHz"] --> MCU_RX["ESP32 RX<br/>Gateway"]
        MCU_RX --> LCD_RX["LCD 16x2 + Buzzer"]
        MCU_RX --> WIFI["Wi-Fi 2,4 GHz"]
    end

    subgraph CLOUD["Dual-Cloud"]
        BLYNK["Blynk IoT Cloud<br/>Mobile + Remote Mute"]
        FB_MON["Firebase /monitoring<br/>Live State"]
        FB_LOG["Firebase /logs<br/>Riwayat Insiden"]
    end

    subgraph UI["Antarmuka Pengguna"]
        APP["Aplikasi Mobile Blynk"]
        WEB["Web Dashboard FireGuard"]
        TABLE["Database Table Viewer"]
    end

    LORA_TX -. "LoRa RF 433 MHz<br/>Paket CSV ber-CRC, 1 Hz" .-> LORA_RX
    WIFI --> BLYNK --> APP
    WIFI --> FB_MON --> WEB
    FB_MON --> TABLE
    FB_LOG --> WEB
    FB_LOG --> TABLE
```

### Protokol Paket LoRa

Paket dikirim sebagai teks CSV ringkas dengan prefiks `K,` dan 8 field data:

```text
K,<level>,<flame>,<gas>,<dhtOk>,<flameAO>,<gasAO>,<suhu>,<lembap>
```

| Parameter | Nilai |
| :--- | :--- |
| Modul / Frekuensi | Ra-02 SX1278 — 433 MHz (`433E6`) |
| Sync Word | `0xF3` (isolasi jaringan privat) |
| CRC | Aktif (`enableCrc`) |
| Modulasi (default library) | SF7, BW 125 kHz, CR 4/5, TX Power 17 dBm |
| Interval pengiriman | 1000 ms (1 Hz) |
| Link timeout RX | 5000 ms |
| Heartbeat web | 6000 ms |

### Logika Klasifikasi Bahaya (`FireLogic`)

Variabel panas: `panas = dhtOk && temp >= 50.0 °C`; status gas: `gas = warm-up 20 s && gasAO >= 1800`.

| Kondisi Flame | Kondisi Gas | Kondisi Panas | Level | Status | Buzzer |
| :---: | :---: | :---: | :---: | :--- | :--- |
| 0 | 0 | 0 | 0 | **AMAN** | Mati (standby) |
| 0 | 1 | 0 | 1 | **WASPADA** | 2000 Hz (0,3 s ON / 2,7 s OFF) |
| 0 | 0 | 1 | 1 | **WASPADA** | 2000 Hz (0,3 s ON / 2,7 s OFF) |
| 0 | 1 | 1 | 2 | **BAHAYA** | 2700 Hz Temporal-3 ISO 8201 |
| 1 | 0/1 | 0/1 | 2 | **BAHAYA** | 2700 Hz Temporal-3 ISO 8201 |

- **BAHAYA** menggunakan pola *Temporal-3* (3× pulsa 500 ms, jeda 1,5 s) pada 2700 Hz.
- **WASPADA** memakai pulsa pendek 300 ms tiap 3 detik pada 2000 Hz.
- **LINK PUTUS** (RX tidak menerima paket > 5 detik) memakai pulsa 100 ms tiap 5 detik pada 1000 Hz; bila link terputus saat status terakhir **BAHAYA**, buzzer tetap mode BAHAYA (*fail-safe*) kecuali diredam manual via Blynk.

### Skema Firebase Realtime Database

| Path | Kegunaan | Metode | Field Utama |
| :--- | :--- | :--- | :--- |
| `/monitoring.json` | Status telemetri terkini (di-overwrite tiap paket) | HTTPS PATCH | `nodeId`, `level`, `flame`, `gas`, `dhtOk`, `flameAO`, `gasAO`, `temp`, `hum`, `rssi`, `lastUpdate` |
| `/logs.json` | Riwayat insiden/anomali (*append*, throttling 15 s) | HTTPS POST | `level`, `flame`, `temp`, `hum`, `gasAO`, `rssi`, `note`, `timestamp` |

Dokumentasi lengkap ERD, DBML, dan kamus data tersedia di [`monitoring/database/DIAGRAM.md`](monitoring/database/DIAGRAM.md) serta [`monitoring/database/schema.dbml`](monitoring/database/schema.dbml).

---

## Perangkat Keras & Skema Wiring

### Daftar Komponen

| Komponen | Spesifikasi | Jumlah | Penempatan & Fungsi |
| :--- | :--- | :---: | :--- |
| Mikrokontroler | ESP32 DOIT DevKit V1 (dual-core, Wi-Fi 2,4 GHz, ADC 12-bit) | 2 | TX & RX |
| Modul Radio | LoRa Ra-02 SX1278 433 MHz + antena eksternal (SPI) | 2 | TX & RX |
| Sensor Suhu & Kelembapan | DHT22 / AM2302 (3,3 V, single-bus digital) | 1 | TX |
| Sensor Gas/Asap | MQ-2 (5 V, AO via pembagi tegangan 10 kΩ / 15 kΩ) | 1 | TX |
| Sensor Nyala Api | Flame Sensor IR (3,3 V, DO active-low & AO) | 1 | TX |
| Display | LCD 16x2 I2C (alamat `0x27`) + logic level converter | 2 | TX & RX |
| Alarm | Buzzer pasif (PWM `tone()`) | 2 | TX & RX |
| Catu Daya TX | 2× baterai Li-ion 18650, step-down LM2596 (5 V) & MP1584 (3,3 V) | 1 set | TX |
| Catu Daya RX | Adaptor DC, step-down LM2596 (5 V) & MP1584 (3,3 V) | 1 set | RX |
| Proteksi | Fuse PPTC 2,5 A, Dioda Schottky 1N5819, kapasitor 100 µF dekat VCC LoRa | — | TX & RX |

> **Catatan proteksi:** kedua step-down dipasang paralel setelah PPTC + dioda 1N5819; pin 3V3 ESP32 tidak disambung ke rail 3,3 V eksternal — rail 3,3 V hanya menyuplai LoRa, DHT22, Flame Sensor, dan sisi LV logic converter. Keluaran AO MQ-2 (5 V) diturunkan ke ±3,0 V melalui pembagi 10 kΩ/15 kΩ sebelum masuk GPIO35.

### Pemetaan Pin GPIO ESP32

| Modul / Periferal | Pin Modul | GPIO TX | GPIO RX | Keterangan |
| :--- | :--- | :---: | :---: | :--- |
| LoRa Ra-02 SX1278 | SCK / MISO / MOSI | 18 / 19 / 23 | 18 / 19 / 23 | Bus VSPI |
| LoRa Ra-02 SX1278 | NSS / RST / DIO0 | 5 / 4 / 26 | 5 / 4 / 26 | `LORA_SS`, `LORA_RST`, `LORA_DIO0` |
| LCD 16x2 I2C | SDA / SCL (via level converter) | 21 / 22 | 21 / 22 | Alamat I2C `0x27` |
| Buzzer Pasif | Signal (+) via R 100 Ω | 13 | 13 | Frekuensi 2700/2000/1000 Hz |
| LED Indikator | Built-in LED | — | 2 | Indikator status remote mute Blynk |
| Sensor DHT22 | DATA | 25 | — | VCC 3,3 V |
| Flame Sensor | DO / AO | 27 / 34 | — | DO active-low, AO ADC |
| Sensor MQ-2 | AO | 35 | — | ADC via pembagi 10 kΩ/15 kΩ |

### Ringkasan Wiring

Diagram wiring lengkap (per koneksi dan pin) didokumentasikan pada file spreadsheet proyek (`TBP/Wiring.xlsx` dan `TBP/wiring-fire-detector.xlsx`, tidak disertakan di repository ini):

- **Jalur daya:** DC IN (+) → PPTC 2,5 A → anoda dioda 1N5819 → katoda ke IN+ step-down 5 V dan 3,3 V; DC IN (−) → GND bersama.
- **Jalur data LoRa:** SPI (GPIO18/19/23) + NSS GPIO5 + RST GPIO4 + DIO0 GPIO26; antena wajib terpasang.
- **Jalur I2C LCD:** GPIO21/22 ESP32 (LV) → logic converter → LCD (HV) agar level 5 V aman bagi ESP32.
- **Jalur sensor TX:** DHT22 ke GPIO25, Flame DO ke GPIO27, Flame AO ke GPIO34, MQ-2 AO via pembagi tegangan ke GPIO35.

---

## Dokumentasi & Hasil Pengujian

### Galeri Perangkat Keras & Demo Sistem

| Kondisi Aman (TX) | Kondisi Aman & Antena LoRa |
| :---: | :---: |
| ![Status aman pada node TX dengan daya tersambung](assets/status-aman-tx-power.jpeg) | ![Status aman pada node dengan antena LoRa](assets/status-aman-antena-lora.jpeg) |
| *Node transmitter menyala dengan adaptor daya, LCD menampilkan "Status Kebakaran AMAN".* | *Node dengan antena LoRa terpasang, LCD menampilkan status AMAN.* |

| Kondisi Bahaya (Pengujian Sensor Api) | Kondisi Bahaya (LCD) |
| :---: | :---: |
| ![Pengujian sensor api dengan pemantik](assets/pengujian-sensor-api.jpeg) | ![LCD menampilkan status bahaya](assets/status-bahaya-lcd.jpeg) |
| *Pengujian nyala api menggunakan pemantik di depan flame sensor; LCD langsung menampilkan "Status Kebakaran !! BAHAYA !!".* | *Tampilan LCD node saat kondisi bahaya aktif disertai indikator LED/switch menyala.* |

![Demo sistem dan dashboard Blynk](assets/demo-sistem-dan-dashboard.jpeg)

*Demo sistem lengkap: dua perangkat node (status AMAN) berdampingan dengan laptop yang menampilkan dashboard **Blynk IoT** (suhu, kelembapan, kadar gas MQ-2, status level) secara real-time.*

### Ringkasan Pengujian

- **Fungsional sensor & klasifikasi:** sistem diuji pada kondisi normal, paparan gas/asap, kenaikan suhu, nyala api langsung, masa warm-up MQ-2, dan kegagalan pembacaan DHT22. Hasil demo menunjukkan LCD dan buzzer merespons sesuai tingkat bahaya (AMAN / WASPADA / BAHAYA / LINK PUTUS).
- **Tautan nirkabel LoRa:** pengujian direncanakan pada skenario LOS dan NLOS (10–500 m) dengan metrik RSSI dan PDR; nilai RSSI terlihat pada serial monitor RX dan ditampilkan di web dashboard.
- **Latensi & fail-safe:** pengujian latensi end-to-end, deteksi link timeout (5 s di RX / 6 s di web), *remote mute* Blynk (V5), dan throttling log Firebase (15 s) tersedia sebagai kerangka pengujian dalam dokumen laporan proyek.

> Data kuantitatif lengkap (tabel pengujian RSSI/PDR/latensi) akan dilengkapi pada laporan akhir dan paper proyek.

---

## Struktur Direktori

```text
.
├── assets/                         # Foto dokumentasi hardware & pengujian
│   ├── demo-sistem-dan-dashboard.jpeg
│   ├── pengujian-sensor-api.jpeg
│   ├── status-aman-antena-lora.jpeg
│   ├── status-aman-tx-power.jpeg
│   └── status-bahaya-lcd.jpeg
├── lora-tx/                        # Firmware Node Transmitter (PlatformIO / ESP32)
│   ├── include/variable.h          # Pin, threshold, interval, frekuensi LoRa
│   ├── lib/
│   │   ├── Buzzer/                 # Pola alarm Temporal-3 & WASPADA
│   │   ├── Dht22Sensor/            # Pembacaan DHT22 non-blocking
│   │   ├── FireDisplay/            # Render LCD 2 halaman bergantian
│   │   ├── FireLogic/              # Klasifikasi Aman/Waspada/Bahaya
│   │   ├── FlameSensor/            # Digital active-low & analog
│   │   ├── LcdHelper/              # Wrapper LCD I2C
│   │   ├── LoraLink/               # Kirim/terima paket LoRa CSV
│   │   └── Mq2Sensor/              # ADC rata-rata 8 sampel & warm-up
│   ├── src/main.cpp                # Loop utama node transmitter
│   └── platformio.ini
├── lora-rx/                        # Firmware Gateway Receiver (PlatformIO / ESP32)
│   ├── include/variable.h          # Pin, Wi-Fi SSID/password, Firebase host
│   ├── lib/
│   │   ├── Buzzer/                 # Pola alarm
│   │   ├── FirebaseGateway/        # HTTPS PATCH /monitoring & POST /logs
│   │   ├── FireDisplay/            # Render LCD
│   │   ├── LcdHelper/              # Wrapper LCD I2C
│   │   └── LoraLink/               # Terima paket LoRa & RSSI
│   ├── src/main.cpp                # Loop gateway + link timeout
│   ├── platformio.ini
│   └── PANDUAN_TEMAN_HARDWARE.md   # Panduan singkat upload & pengujian RX
├── monitoring/                     # Web monitoring & database Firebase
│   ├── web/index.html              # Dashboard FireGuard (HTML5, Tailwind, Chart.js)
│   └── database/
│       ├── README.md               # Panduan Firebase Realtime Database
│       ├── DIAGRAM.md              # ERD, arsitektur & data dictionary
│       ├── schema.dbml             # Skema DBML (dbdiagram.io)
│       ├── schema.json             # Contoh struktur data
│       ├── firebase-config.json    # Konfigurasi project Firebase
│       ├── database.rules.json     # Security rules
│       ├── diagram-visual.html     # Halaman visual ERD & flowchart
│       ├── table-viewer.html       # Table explorer + filter + ekspor CSV
│       └── test-simulator.html     # Simulator pengiriman data ke Firebase
├── .gitignore                      # Mengabaikan folder TBP/
└── README.md
```

---

## Instalasi, Konfigurasi & Menjalankan Proyek

### Prasyarat

- [VS Code](https://code.visualstudio.com/) + ekstensi **PlatformIO IDE**
- Board **ESP32 DOIT DevKit V1** dan kabel USB data
- Akun Firebase dengan project Realtime Database (URL sesuai `FIREBASE_HOST`)
- Hotspot seluler **2,4 GHz** untuk koneksi Wi-Fi gateway RX

### 1. Clone Repository

```bash
git clone https://github.com/Syaasr/sistem-pendeteksi-kebakaran.git
cd sistem-pendeteksi-kebakaran
```

### 2. Flash Node Transmitter (`lora-tx`)

1. Buka folder `lora-tx/` di VS Code dengan PlatformIO.
2. Pastikan parameter di `lora-tx/include/variable.h` sesuai wiring (pin, `MQ2_THRESHOLD = 1800`, `TEMP_ALARM_C = 50.0`, `SEND_INTERVAL = 1000`).
3. Colokkan ESP32 TX, sesuaikan `upload_port`/`monitor_port` di `lora-tx/platformio.ini` bila perlu.
4. Klik **PlatformIO: Upload**. Buka Serial Monitor (`115200 baud`) untuk melihat log `TX lvl=...`.

### 3. Flash Gateway Receiver (`lora-rx`)

1. Buka folder `lora-rx/` di PlatformIO.
2. Atur Wi-Fi hotspot pada `lora-rx/include/variable.h`:

   ```cpp
   #define WIFI_SSID       "NamaHotspotKamu"
   #define WIFI_PASSWORD   "PasswordHotspotKamu"
   #define FIREBASE_HOST   "https://<project-id>-default-rtdb.<region>.firebasedatabase.app"
   ```

3. Opsional: perbarui `monitoring/database/firebase-config.json` sesuai project Firebase Anda.
4. Upload `lora-rx` ke ESP32 RX. Pada Serial Monitor akan terlihat log `[Gateway] Wi-Fi Terhubung!` dan `[Firebase] Data live terkirim!`.

### 4. Menjalankan Web Dashboard FireGuard

Dashboard membutuhkan koneksi internet untuk memuat CDN (Tailwind, Chart.js, Firebase SDK). Jalankan dari root repository:

```bash
python -m http.server 8000
```

Lalu buka di browser:

- Dashboard utama: `http://localhost:8000/monitoring/web/index.html`
- Table Explorer: `http://localhost:8000/monitoring/database/table-viewer.html`
- Visual ERD/Diagram: `http://localhost:8000/monitoring/database/diagram-visual.html`
- Simulator data: `http://localhost:8000/monitoring/database/test-simulator.html`

### 5. Konfigurasi Firebase

1. Di Firebase Console → **Realtime Database**, buat project dan salin URL database ke `FIREBASE_HOST`.
2. Atur **Rules** (lihat `monitoring/database/README.md`); untuk pengembangan prototipe:

   ```json
   {
     "rules": {
       ".read": true,
       ".write": true
     }
   }
   ```

   > Aturan terbuka hanya untuk prototipe. Untuk produksi, terapkan autentikasi/token dan batasan path.

3. Pastikan struktur data `/monitoring` dan `/logs` sesuai `monitoring/database/schema.json`.

### 6. Uji Coba Sistem

1. Nyalakan hotspot 2,4 GHz, lalu nyalakan Node RX dan TX.
2. Pastikan LCD RX menampilkan data sensor dari TX.
3. Sulut pemantik api di depan flame sensor atau berikan paparan gas/asap ke MQ-2 (setelah warm-up 20 detik).
4. Amati perubahan LCD, pola buzzer, dashboard Blynk, dan web FireGuard dari status AMAN → WASPADA → BAHAYA.

---

## Tim Pengembang

**Kelompok 3 — Wireless & Mobile Computing**

| Nama | NIM | Peran |
| :--- | :---: | :--- |
| Argya Seno Ahmadi Rizqullah | L0124004 | Pengembang |
| Daniel Ferdian Napitupulu | L0124008 | Pengembang |
| Lutfiyah Istiana | L0124022 | Pengembang |
| Syaikhasril Maulana Firdaus | L0124077 | Pengembang |
| Muhammad Alfin Hasan | L0124105 | Pengembang |

**Referensi Utama**

> M. Vijaya Laxmi, G. Sudheer, M. C. Reddaiah, and G. Tharun, *"An IoT Based Real Time Forest Fire Detection & Alerting System Using LoRa Communication,"* International Journal of Engineering Development and Research (IJEDR), vol. 14, no. 2, pp. 345–353, Apr. 2026.

---

<p align="center">Dibuat untuk Final Project mata kuliah Wireless & Mobile Computing — Universitas Sebelas Maret, 2026.</p>
