# Laporan Pengujian Non-Fungsional (Load, Race Condition & Fault Tolerance) — SIUDES

- **Tiket:** `#10 [M4-01]`
- **Branch:** `feat/m4-01-load-race-test`
- **Tanggal Eksekusi:** 9 Desember 2026
- **Target API Gateway:** `http://localhost:8081` (Nginx Reverse Proxy)
- **Skrip Pengujian:**
  - Load Test: `tests/load/locustfile.py` (kompatibel Locust CLI + fallback headless runner Python 3 stdlib)
  - Concurrency & Resilience Test: `tests/load/test_resilience_and_concurrency.py` (Python 3 stdlib: `concurrent.futures`, `urllib.request`, `subprocess`, `threading`)

---

## Ringkasan Hasil Pengujian Non-Fungsional

| Kategori Pengujian | Skenario | Target / Kriteria Lulus | Hasil Aktual | Status |
|---|---|---|---|---|
| **Load Testing** | Beban campuran 30 virtual users selama 20 detik lintas 3 role (`ADMIN_UNIT`, `KASIR`, `KEPALA_DESA`) | Error rate `< 1%`, layanan stabil tanpa timeout/5xx | **581 request**, **26.55 RPS**, **0.00% error rate** (0 gagal) | **PASS** |
| **Concurrency / Race Condition** | 20 request paralel serentak `POST /api/finance/invoices/{code}/pay` oleh `KASIR` pada 1 invoice `UNPAID` | Tepat **1× `200 OK`** dan **19× `409 ALREADY_PAID`** (0 double payment) | **1× `200 OK`**, **19× `409 ALREADY_PAID`**, `0` error lain (burst `346.88 ms`) | **PASS** |
| **Fault Tolerance / Crash Recovery** | Hentikan `billing-worker`, kirim 5 transaksi `POST /api/unit/usage`, lalu nyalakan kembali worker | 5/5 API tetap `201 Created` saat worker mati; seluruh 5 tagihan pulih tanpa hilang/ganda | 5/5 `201 Created` (`avg 123.25 ms`); **5/5 invoice pulih dalam `1.41 s`** (0 hilang, 0 ganda) | **PASS** |

---

## 1. Pengujian Beban Campuran (Load Testing)

### Konfigurasi Eksekusi
- **Perintah:** `python3 tests/load/locustfile.py --host http://localhost:8081 --users 30 --duration 20`
  *(Fallback headless runner Python stdlib digunakan karena binary `locust` belum terpasang di host; skrip yang sama juga kompatibel dijalankan via `locust -f tests/load/locustfile.py --headless -u 30 -r 10 -t 20s --host http://localhost:8081`.)*
- **Virtual Users:** `30` konkuren (think time acak `0.20s – 0.80s`)
- **Durasi:** `20.0 s` (total elapsed hingga seluruh in-flight request selesai: `21.89 s`)
- **Proporsi Beban Campuran:**
  - `POST /api/unit/usage` (`X-User-Role: ADMIN_UNIT`, bobot 2)
  - `GET /api/finance/invoices` (`X-User-Role: KASIR`, bobot 3)
  - `GET /api/finance/summary` (`X-User-Role: KEPALA_DESA`, bobot 2)

### Tabel Metrik Hasil Aktual

| Endpoint & Role | Requests | Failures | Error Rate | RPS | Avg (ms) | p50 (ms) | p95 (ms) | Max (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `POST /api/unit/usage` (`ADMIN_UNIT`) | 175 | 0 | 0.00% | 8.00 | 1776.72 | 1885.64 | 2267.41 | 2449.66 |
| `GET /api/finance/invoices` (`KASIR`) | 238 | 0 | 0.00% | 10.87 | 17.15 | 16.75 | 28.81 | 59.37 |
| `GET /api/finance/summary` (`KEPALA_DESA`) | 168 | 0 | 0.00% | 7.68 | 11.90 | 11.45 | 20.65 | 38.78 |
| **AGGREGATED TOTAL** | **581** | **0** | **0.00%** | **26.55** | **545.62** | **17.32** | **2153.41** | **2449.66** |

> **Catatan p99 Agregat:** `2305.52 ms`.

### Analisis Performa
- **Zero Error (`0.00%`):** Seluruh 581 request di bawah 30 concurrent users berhasil tanpa satupun HTTP 5xx maupun timeout.
- **Performa Layanan Keuangan (`finance-service`):** Berjalan sangat responsif dengan FastAPI + AsyncPG (`p95 = 28.81 ms` untuk daftar tagihan dan `p95 = 20.65 ms` untuk ringkasan Kepala Desa).
- **Karakteristik Layanan Unit (`unit-service`):** `POST /api/unit/usage` memiliki `p95 = 2267.41 ms` karena container pengembangan Laravel menjalankan built-in server PHP (`artisan serve`, single-threaded) sekaligus melakukan transaksi PostgreSQL dan publish sinkron dengan *publisher confirms* ke RabbitMQ. Meski antrean request menaikkan latensi write pada beban 30 user simultan, seluruh 175 transaksi tetap selesai dengan status `201 Created` tanpa gagal.

---

## 2. Pengujian Concurrency / Race Condition Kasir (20 Request Konkuren)

### Mekanisme Pengujian
1. Membuat 1 transaksi pemakaian baru (`PLG-001`, `AIR`, `10.5 m³`) hingga `billing-worker` membentuk invoice `UNPAID`: `INV-20261209-C45084DF` (`event_id = db20a43b-a4ac-4e55-9d51-2d98d1cac120`).
2. Menembakkan **20 request** `POST /api/finance/invoices/INV-20261209-C45084DF/pay` (`X-User-Role: KASIR`) secara serentak menggunakan `ThreadPoolExecutor(max_workers=20)` yang disinkronkan dengan `threading.Barrier(20)`.

### Hasil Aktual

| Metrik | Nilai Aktual |
|---|---|
| Invoice Uji | `INV-20261209-C45084DF` |
| Jumlah Request Konkuren | `20` |
| Respons HTTP `200 OK` (`status=PAID`) | **1** (`paid_at = 2026-12-09T12:38:40.306224Z`) |
| Respons HTTP `409` (`error.code = ALREADY_PAID`) | **19** |
| Respons Lain / Error Tak Terduga | **0** |
| Total Durasi Burst (20 request) | `346.88 ms` |
| Latensi Rata-rata / p95 / Maksimum | `316.90 ms` / `325.95 ms` / `326.77 ms` |
| Status Akhir Invoice di `db_siudes_finance` | `PAID` (tepat 1 baris, 0 double payment) |

**Kesimpulan:** Mekanisme *PostgreSQL Pessimistic Locking* (`SELECT ... FOR UPDATE`) pada endpoint pelunasan kasir berhasil mencegah *race condition* dan *double payment* secara sempurna (**1 vs 19**).

---

## 3. Pengujian Fault Tolerance / Crash Recovery (`billing-worker`)

### Mekanisme Pengujian
1. Menghentikan sementara container consumer: `docker compose stop billing-worker`.
2. Mengirim 5 transaksi pemakaian `POST /api/unit/usage` (`PLG-001` s.d. `PLG-005` dengan kombinasi `AIR`, `SAMPAH`, `ALSINTAN`) saat worker mati.
3. Memverifikasi `0/5` invoice terbentuk selama worker mati (pesan tertahan secara persisten di queue `finance.billing.queue` RabbitMQ).
4. Menyalakan kembali container: `docker compose start billing-worker` dan mengukur waktu hingga seluruh 5 tagihan otomatis terbentuk serta memverifikasi tidak ada pesan hilang atau ganda.

### Hasil Aktual

| Metrik | Nilai Aktual |
|---|---|
| Waktu `docker compose stop billing-worker` | `0.35 s` |
| Respons `POST /api/unit/usage` Saat Worker Mati | **5/5 HTTP `201 Created`** |
| Latensi `unit-service` Saat Worker Mati (Avg / p95 / Max) | `123.25 ms` / `131.15 ms` / `132.51 ms` |
| Invoice Terbentuk Saat Worker Mati | `0/5` (antre aman di RabbitMQ durable queue) |
| Waktu `docker compose start billing-worker` | `0.35 s` |
| Waktu Drain 5 Pesan Setelah Container Start | `1.06 s` |
| **Total Waktu Pemulihan (`billing-worker`)** | **`1.41 s`** |
| Jumlah Invoice Terbentuk Setelah Recovery | **5/5 unik** (`0` hilang, `0` duplikat) |
| Kode Invoice Hasil Recovery | `INV-20261209-444CD669`, `INV-20261209-6256445F`, `INV-20261209-7D8AD356`, `INV-20261209-5944F7D6`, `INV-20261209-C58D6FA0` |

**Kesimpulan:** Arsitektur *asynchronous event-driven* dengan *durable exchange* (`siudes.events`), *durable queue* (`finance.billing.queue`), pesan persisten (`delivery_mode=2`), serta `manual_ack` + `UNIQUE(event_id)` pada `billing-worker` terbukti tahan terhadap *worker crash* tanpa menurunkan ketersediaan `unit-service` dan tanpa kehilangan maupun duplikasi data transaksi.

---

## 4. Bukti Output Eksekusi Aktual

### A. Output Load Test (`locustfile.py`)

```text
=== SIUDES Mixed-Workload Load Test (Python stdlib fallback runner) ===
Target Host   : http://localhost:8081
Virtual Users : 30
Duration      : 20.0 s
Think Time    : 0.20s - 0.80s

Endpoint                                 |   Reqs |  Fail |   Err% |     RPS |  Avg(ms) |  p50(ms) |  p95(ms) |  Max(ms)
------------------------------------------------------------------------------------------------------------------------
POST /api/unit/usage [ADMIN_UNIT]        |    175 |     0 |  0.00% |    8.00 |  1776.72 |  1885.64 |  2267.41 |  2449.66
GET /api/finance/invoices [KASIR]        |    238 |     0 |  0.00% |   10.87 |    17.15 |    16.75 |    28.81 |    59.37
GET /api/finance/summary [KEPALA_DESA]   |    168 |     0 |  0.00% |    7.68 |    11.90 |    11.45 |    20.65 |    38.78
------------------------------------------------------------------------------------------------------------------------
AGGREGATED TOTAL                         |    581 |     0 |  0.00% |   26.55 |   545.62 |    17.32 |  2153.41 |  2449.66

Elapsed: 21.89s | p99: 2305.52ms | Error Rate: 0.00%
```

### B. Output Uji Race Condition & Crash Recovery (`test_resilience_and_concurrency.py`)

```text
=== SIUDES Concurrency & Resilience Test Suite (Gateway: http://localhost:8081) ===

[1/2] Menjalankan Uji Race Condition Kasir (20 Request Konkuren)...
      Invoice siap diuji: INV-20261209-C45084DF (event_id=db20a43b-a4ac-4e55-9d51-2d98d1cac120, status=UNPAID)
[PASS] Race Condition Kasir: 200 OK = 1, 409 ALREADY_PAID = 19, other = 0 | burst=346.88ms, avg=316.9ms, p95=325.95ms, max=326.77ms

[2/2] Menjalankan Uji Fault Tolerance / Crash Recovery (billing-worker, 5 transaksi)...
      billing-worker dihentikan (0.35s).
      5/5 transaksi POST /api/unit/usage sukses 201 Created saat worker mati (avg=123.25ms, max=132.51ms).
      Verifikasi saat worker mati: 0/5 invoice terbentuk (pesan aman antre di RabbitMQ).
[PASS] Crash Recovery billing-worker: 5/5 invoice terbentuk (0 hilang, 0 ganda) | total_recovery=1.41s (docker_start=0.35s, drain=1.06s)

=== RINGKASAN: 2/2 PENGUJIAN NON-FUNGSIONAL PASS ===
```
