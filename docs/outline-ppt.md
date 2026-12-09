# Kerangka Slide Presentasi & Checklist Live Demo — SIUDES

Dokumen ini disusun selaras dengan `docs/draft-artikel-ilmiah.md` untuk presentasi Final Project Mata Kuliah **Sistem Terdistribusi** (durasi ideal 10–15 menit termasuk *live demo*).

---

## Susunan Slide Presentasi (11 Slide)

### Slide 1 — Judul & Identitas Tim
- **Judul:** Rancang Bangun Sistem Informasi Unit Usaha Desa (**SIUDES**) Berbasis Arsitektur Microservices Polyglot dan Event-Driven untuk BUMDes Wilayah Jember
- **Tim Pengembang:**
  - Ahmad Rafif Nandra U. (`242410102018`)
  - Ridho Rizky Prasetyo (`242410102055`)
  - Firsandi Andraw Febriansyah (`242410102056`)
- **Institusi:** Program Studi Teknologi Informasi, Fakultas Ilmu Komputer, Universitas Jember (`firsandiandra@gmail.com`)
- **Visual:** Logo/banner antarmuka Landing Page SIUDES.

### Slide 2 — Latar Belakang & Permasalahan BUMDes Wilayah Jember
- BUMDes mengelola beberapa unit usaha sekaligus: **Air Bersih (`m³`)**, **Pengelolaan Sampah (`bulan`)**, dan **Sewa Alsintan (`jam`)**.
- **4 Masalah Utama Sistem Konvensional/Monolitik:**
  1. Pencatatan unit terikat erat dengan penagihan (gangguan satu modul menghentikan operasional lapangan).
  2. Risiko duplikasi tagihan saat pengiriman ulang transaksi.
  3. Potensi *race condition* / *double payment* di loket kasir.
  4. Keterlambatan laporan pendapatan & piutang bagi Kepala Desa (masih manual/refresh berkala).

### Slide 3 — Tujuan & Metodologi Pengembangan (SDLC V-Model)
- **Tujuan:** Membangun sistem terdistribusi yang *decoupled*, tahan gagal (*fault tolerant*), bebas pembayaran ganda, dan menyajikan pembaruan keuangan real-time.
- **Metodologi V-Model (4 Fase, 19 Nov – 10 Des 2026):**
  - **Fase 1:** Kontrak API/DB, Docker Compose, Nginx Gateway, skeleton layanan.
  - **Fase 2:** Integrasi RabbitMQ, Idempotent Consumer, Pessimistic Locking, SSE `LISTEN/NOTIFY`.
  - **Fase 3:** Antarmuka Vue 3 (3 role) + Uji Black-Box E2E (`UC-01` s.d. `UC-06`).
  - **Fase 4:** Load Test, Uji Race Condition, Uji Crash Recovery, dan Dokumentasi Akhir.
- **Visual:** Diagram V-Model yang menghubungkan setiap fase desain dengan pengujiannya.

### Slide 4 — Arsitektur Polyglot & Database-per-Service
- **Polyglot Stack:**
  - `Nginx` (`:8081`) sebagai API Gateway & *Service Discovery* via Docker DNS (`siudes-net`).
  - `Frontend` (Vue 3 + Tailwind CSS) untuk 3 peran (`ADMIN_UNIT`, `KASIR`, `KEPALA_DESA`).
  - `unit-service` (PHP 8.3) → basis data terisolasi **`db_siudes_unit`** (`unit_tariffs`, `customers`, `usage_records`).
  - `finance-service` & `billing-worker` (Python FastAPI + AsyncPG + Pika) → basis data terisolasi **`db_siudes_finance`** (`invoices`, `payment_logs`).
- **Prinsip Kunci:** Tidak ada akses lintas database langsung; seluruh perhitungan nominal menggunakan tipe presisi tetap (`Decimal` / `NUMERIC(14,2)`).
- **Visual:** Diagram arsitektur SIUDES (diambil dari `README.md`).

### Slide 5 — Alur Event-Driven RabbitMQ & Idempotent Consumer
- `unit-service` menyimpan `usage_records` dan memublikasikan event `usage.recorded` ke *durable topic exchange* `siudes.events` menggunakan **AMQP 0-9-1 Publisher Confirms** dan pesan persisten (`delivery_mode=2`).
- `billing-worker` membaca antrean persisten `finance.billing.queue` (`prefetch_count=1`) dan mengeksekusi:
  - `INSERT INTO invoices ... ON CONFLICT (event_id) DO NOTHING` (menjamin **idempotensi**).
  - `manual_ack` dilakukan **hanya setelah `commit()`** ke PostgreSQL berhasil.
- **Manfaat:** Jika `billing-worker` mati, `unit-service` tetap beroperasi penuh dan pesan aman mengantre di RabbitMQ.

### Slide 6 — Pessimistic Locking Kasir & Real-Time SSE (`LISTEN/NOTIFY`)
- **Pencegahan Double Payment (`POST /api/finance/invoices/{code}/pay`):**
  - Transaksi atomik menggunakan **`SELECT ... FOR UPDATE`** (`with_for_update()`).
  - Permintaan pertama melunasi (`200 OK`, tulis `payment_logs`), permintaan konkuren lain langsung ditolak dengan **`409 ALREADY_PAID`**.
- **Pembaruan Real-Time Dasbor Kepala Desa (`GET /api/finance/stream`):**
  - `billing-worker` & `finance-service` memicu `pg_notify('siudes_invoice_events', ...)` pasca-`commit()`.
  - `finance-service` (`sse-starlette` + `asyncpg`) menjalankan `LISTEN` dan mendorong event `invoice_updated` ke browser melalui Nginx (`proxy_buffering off`) dengan latensi `~12 ms`.

### Slide 7 — Implementasi Antarmuka 3 Peran Pengguna
- **Tangkapan Layar / Sorotan Fitur di `http://localhost:8081`:**
  1. **Landing Page (`/`)**: Ringkasan unit usaha BUMDes & alur kerja sistem.
  2. **Admin Unit (`ADMIN_UNIT`)**: Form input pemakaian unit (`AIR`/`SAMPAH`/`ALSINTAN`), estimasi total otomatis, konfirmasi `event_id`.
  3. **Loket Kasir (`KASIR`)**: Daftar tagihan dengan filter `ALL`/`UNPAID`/`PAID`, tombol **Lunasi Tagihan**, proteksi konflik `409`.
  4. **Dashboard Kepala Desa (`KEPALA_DESA`)**: Total pendapatan, total piutang, rincian per unit, dan stream tagihan real-time tanpa refresh.

### Slide 8 — Hasil Pengujian Fungsional Black-Box (`UC-01` s.d. `UC-06`)
- **Skrip:** `python3 tests/blackbox/test_e2e_use_cases.py` → **6 / 6 PASS (100%)**.
- Ringkasan tabel hasil:
  - `UC-01`: RBAC (`401` / `403` / `200`) & master data lengkap (`AIR`, `SAMPAH`, `ALSINTAN`, `PLG-001`..`PLG-005`).
  - `UC-02`: Validasi (`422` untuk `<= 0`) & pencatatan `201 Created` (`12,5 × 2.500 = 31.250`).
  - `UC-03`: Pembuatan invoice otomatis oleh `billing-worker` (`UNPAID`).
  - `UC-04`: Pelunasan kasir (`200 OK`) & proteksi bayar ulang (`409 ALREADY_PAID`).
  - `UC-05`: Konsolidasi akurat `total_revenue` & `total_unpaid` di laporan Kepala Desa.
  - `UC-06`: Pengiriman event SSE `invoice_updated` secara real-time dalam **`~12 ms`**.

### Slide 9 — Hasil Pengujian Non-Fungsional: Load Test (30 VU)
- **Konfigurasi:** 30 virtual users simultan, 20 detik, beban campuran lintas 3 peran (`tests/load/locustfile.py`).
- **Hasil Utama:**
  - Total: **581 request**, **26,55 RPS**, **0,00% error rate** (`0` gagal).
  - `GET /api/finance/invoices` (`KASIR`): **p95 `28,81 ms`** (`10,87 RPS`).
  - `GET /api/finance/summary` (`KEPALA_DESA`): **p95 `20,65 ms`** (`7,68 RPS`).
  - `POST /api/unit/usage` (`ADMIN_UNIT`): **p95 `2267,41 ms`** (`8,00 RPS`, `0%` error) — dipengaruhi *built-in PHP single-threaded dev server* + *publisher confirms* sinkron.

### Slide 10 — Hasil Pengujian Non-Fungsional: Race Condition & Crash Recovery
- **Uji Konkurensi / Race Condition Kasir (20 Thread Serentak):**
  - Tepat **1× HTTP `200 OK`** (`status=PAID`) vs **19× HTTP `409 ALREADY_PAID`**.
  - **0 pembayaran ganda**, total burst `346,88 ms`.
- **Uji Fault Tolerance / Crash Recovery (`billing-worker`):**
  - `docker compose stop billing-worker` → **5/5 `POST /api/unit/usage` tetap `201 Created`** (`avg 123,25 ms`), pesan aman antre di RabbitMQ (`0/5` invoice saat worker mati).
  - `docker compose start billing-worker` → seluruh **5/5 invoice otomatis pulih dalam `1,41 detik`** (`0` hilang, `0` duplikat).

### Slide 11 — Kesimpulan & Rencana Pengembangan Lanjutan
- **Kesimpulan:** SIUDES terbukti memenuhi standar keandalan sistem terdistribusi: *decoupled*, idempoten, bebas *race condition*, tahan gagal (*1,41 s recovery*), dan real-time (*~12 ms SSE*) dengan **6/6 PASS** fungsional dan **0,00% error** pada uji beban.
- **Pengembangan Lanjutan:**
  - Migrasi server runtime `unit-service` ke PHP-FPM / Laravel Octane untuk menurunkan p95 write.
  - Implementasi autentikasi JWT/OAuth2 terpusat serta pemantauan metrik dengan Prometheus & Grafana.
- **Penutup:** Sesi **Live Demo** & Tanya Jawab.

---

## Live Demo Checklist (Langkah Demonstrasi Langsung)

### Persiapan Sebelum Presentasi
- [ ] Pastikan seluruh kontainer aktif dan sehat: `docker compose ps` (7 kontainer `Up`/`Healthy`).
- [ ] Pastikan migrasi & seeder sudah berjalan (`make migrate && make seed`).
- [ ] Buka 3 jendela/tab browser berdampingan (atau *split screen*):
  - **Tab 1:** `http://localhost:8081/workspace` dengan peran **`ADMIN_UNIT`**.
  - **Tab 2:** `http://localhost:8081/workspace` dengan peran **`KASIR`**.
  - **Tab 3:** `http://localhost:8081/workspace` dengan peran **`KEPALA_DESA`** (pastikan indikator koneksi SSE aktif).
- [ ] Buka **Tab 4 (opsional):** RabbitMQ Management UI (`http://localhost:15672`, login `siudes`/`siudes123`, menu *Queues* → `finance.billing.queue`).
- [ ] Siapkan terminal di root proyek SIUDES untuk demo otomatis.

### Skenario Live Demo (5–6 Menit)
1. **Demo End-to-End Real-Time (UI):**
   - [ ] Di **Tab 1 (`ADMIN_UNIT`)**, pilih pelanggan `PLG-001`, unit `AIR`, masukkan pemakaian misal `10` m³, lalu klik submit. Tunjukkan notifikasi `event_id` & `total_amount` (`Rp 25.000`).
   - [ ] Arahkan perhatian ke **Tab 3 (`KEPALA_DESA`)**: tunjukkan nilai **Piutang (`total_unpaid`)** dan daftar tagihan terbaru langsung bertambah **tanpa refresh halaman** (via RabbitMQ → `billing-worker` → `pg_notify` → SSE).
   - [ ] Di **Tab 2 (`KASIR`)**, temukan tagihan `UNPAID` tersebut lalu klik **Lunasi Tagihan**.
   - [ ] Kembali ke **Tab 3 (`KEPALA_DESA`)**: tunjukkan **Total Pemasukan (`total_revenue`)** langsung naik dan **Piutang** langsung turun secara real-time.
2. **Demo Bukti Pengujian Otomatis (Terminal):**
   - [ ] Jalankan Black-Box E2E test:
     ```bash
     python3 tests/blackbox/test_e2e_use_cases.py
     ```
     Tunjukkan hasil **`6/6 USE CASE PASS`** beserta latensi SSE (`~12 ms`).
   - [ ] Jalankan Uji Race Condition (20 thread) & Crash Recovery (`billing-worker`):
     ```bash
     python3 tests/load/test_resilience_and_concurrency.py
     ```
     Tunjukkan output **`200 OK = 1, 409 ALREADY_PAID = 19`** dan **`5/5 invoice terbentuk | total_recovery ~1.4s`**.
3. **Demo Opsional (Jika Waktu Tersisa):**
   - [ ] Jalankan Load Test singkat (`--users 30 --duration 10`) atau tunjukkan grafik antrean di RabbitMQ Management UI (`http://localhost:15672`).
