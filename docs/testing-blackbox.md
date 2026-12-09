# Laporan Pengujian Fungsional Black-Box (End-to-End) — SIUDES

- **Tiket:** `#9 [M3-03]`
- **Branch:** `feat/m3-03-blackbox-test`
- **Tanggal Eksekusi:** 9 Desember 2026
- **Target API Gateway:** `http://localhost:8081` (Nginx Reverse Proxy)
- **Skrip Otomatis:** `tests/blackbox/test_e2e_use_cases.py` (Python 3 stdlib: `urllib.request`, `http.client`, `decimal`, `threading`)
- **Perintah Eksekusi:** `python3 tests/blackbox/test_e2e_use_cases.py`

---

## Ringkasan Hasil Pengujian

| Total Skenario | PASS | FAIL | Tingkat Kelulusan |
|---:|---:|---:|---:|
| 6 (`UC-01` s.d. `UC-06`) | 6 | 0 | **100%** |

---

## Tabel Skenario Pengujian Fungsional (`UC-01` s.d. `UC-06`)

| ID | Skenario Use Case | Input / Aksi | Ekspektasi | Hasil Aktual | Status |
|---|---|---|---|---|---|
| **UC-01** | Akses Master Data & RBAC | 1. `GET /api/unit/master` tanpa header `X-User-Role`<br>2. `GET /api/unit/master` dengan `X-User-Role: INVALID_ROLE`<br>3. `GET /api/unit/master` dengan `X-User-Role: ADMIN_UNIT` | 1. HTTP `401` (`success: false`)<br>2. HTTP `403` (`success: false`)<br>3. HTTP `200` (`success: true`), mengembalikan 3 tarif (`AIR`, `SAMPAH`, `ALSINTAN`) serta pelanggan `PLG-001` s.d. `PLG-005` | 1. HTTP `401`<br>2. HTTP `403`<br>3. HTTP `200`; tarif `AIR=2500.00`, `SAMPAH=15000.00`, `ALSINTAN=50000.00` dan pelanggan `PLG-001`..`PLG-005` lengkap | **PASS** |
| **UC-02** | Pencatatan Pemakaian Unit Usaha | 1. `POST /api/unit/usage` dengan `X-User-Role: KASIR`<br>2. `POST /api/unit/usage` (`ADMIN_UNIT`) dengan `usage_amount: 0` dan `-5`<br>3. `POST /api/unit/usage` (`ADMIN_UNIT`) dengan `{"customer_code":"PLG-001","unit_type":"AIR","usage_amount":12.5}` | 1. HTTP `403`<br>2. HTTP `422` untuk `usage_amount <= 0`<br>3. HTTP `201 Created`, menghasilkan `event_id` (UUID v4) dan `total_amount` presisi (`12.50 × 2500.00 = 31250.00`) | 1. HTTP `403`<br>2. HTTP `422` untuk `0` dan `-5`<br>3. HTTP `201 Created`; `event_id=1eb32296-e81f-4b3c-b18a-022c6170bcbb`, `total_amount=31250.00` | **PASS** |
| **UC-03** | Pembuatan Tagihan Otomatis via RabbitMQ Worker | Polling `GET /api/finance/invoices?status=UNPAID` (`X-User-Role: KASIR`) untuk `event_id` dari UC-02 | Event `usage.recorded` otomatis dikonsumsi `billing-worker` dari `finance.billing.queue` dan menghasilkan invoice `UNPAID` dengan `customer_code`, `unit_type`, `usage_amount`, `tariff_rate`, dan `total_amount` identik | Ditemukan `invoice_code=INV-20261209-56B28DAD`, `status=UNPAID`, `customer_code=PLG-001`, `unit_type=AIR`, `total_amount=31250.00` | **PASS** |
| **UC-04** | Pelunasan Tagihan di Loket Kasir | 1. `POST /api/finance/invoices/INV-20261209-56B28DAD/pay` dengan `X-User-Role: ADMIN_UNIT`<br>2. Endpoint sama dengan `X-User-Role: KASIR`<br>3. Panggil ulang endpoint sama dengan `X-User-Role: KASIR` | 1. HTTP `403`<br>2. HTTP `200 OK`, status berubah `PAID` dengan timestamp `paid_at` UTC<br>3. HTTP `409 Conflict` dengan `error.code = "ALREADY_PAID"` | 1. HTTP `403`<br>2. HTTP `200 OK`, `status=PAID`, `paid_at=2026-12-09T12:29:34.835842Z`<br>3. HTTP `409` dengan `error.code=ALREADY_PAID` | **PASS** |
| **UC-05** | Konsolidasi Keuangan & Laporan Kepala Desa | Bandingkan `GET /api/finance/summary` (`X-User-Role: KEPALA_DESA`) sebelum dan sesudah pelunasan UC-04 | `total_revenue` naik `+31250.00`, `total_unpaid` turun `-31250.00`, serta `by_unit.AIR.paid` naik `+31250.00` dan `by_unit.AIR.unpaid` turun `-31250.00` secara presisi (`Decimal`) | HTTP `200`; `total_revenue`: `38750.00 → 70000.00` (`+31250.00`), `total_unpaid`: `85000.00 → 53750.00` (`-31250.00`), `by_unit[AIR].paid=70000.00`, `unpaid=38750.00` | **PASS** |
| **UC-06** | Real-Time SSE Stream | 1. Buat tagihan baru (`PLG-002`, `SAMPAH`, `usage_amount=1`) hingga `UNPAID` (`INV-20261209-8D6A3EB3`)<br>2. Buka stream `GET /api/finance/stream?role=KEPALA_DESA`<br>3. Picu pelunasan via `POST /api/finance/invoices/INV-20261209-8D6A3EB3/pay` (`KASIR`) | Koneksi SSE `text/event-stream` menerima event `invoice_updated` berisi `{"success":true,"data":{"invoice_code":"INV-20261209-8D6A3EB3","status":"PAID"},"error":null}` secara real-time tanpa polling | Klien SSE menerima event `invoice_updated` untuk `INV-20261209-8D6A3EB3` (`status=PAID`) secara real-time dengan latensi `~12 ms` | **PASS** |

---

## Bukti Output Eksekusi

```text
=== SIUDES Black-Box E2E Test Suite (Gateway: http://localhost:8081) ===

[PASS] UC-01 - Akses Master Data & RBAC
       No role=401, invalid role=403, ADMIN_UNIT=200; tariffs=['AIR', 'ALSINTAN', 'SAMPAH'] (AIR=2500.00, ALSINTAN=50000.00, SAMPAH=15000.00), customers=['PLG-001', 'PLG-002', 'PLG-003', 'PLG-004', 'PLG-005'] ditemukan.

[PASS] UC-02 - Pencatatan Pemakaian Unit Usaha
       KASIR=403, usage<=0=422, ADMIN_UNIT=201; event_id=1eb32296-e81f-4b3c-b18a-022c6170bcbb, 12.50 x 2500.00 = 31250.00.

[PASS] UC-03 - Pembuatan Tagihan Otomatis via RabbitMQ Worker
       Event 1eb32296-e81f-4b3c-b18a-022c6170bcbb diproses billing-worker -> invoice_code=INV-20261209-56B28DAD, status=UNPAID, total_amount=31250.00.

[PASS] UC-04 - Pelunasan Tagihan di Loket Kasir
       ADMIN_UNIT=403, KASIR=200 (invoice=INV-20261209-56B28DAD, status=PAID, paid_at=2026-12-09T12:29:34.835842Z), bayar ulang=409 ALREADY_PAID.

[PASS] UC-05 - Konsolidasi Keuangan & Laporan Kepala Desa
       KEPALA_DESA=200; total_revenue 38750.00 -> 70000.00 (+31250.00), total_unpaid 85000.00 -> 53750.00 (-31250.00), by_unit[AIR].paid=70000.00, unpaid=38750.00.

[PASS] UC-06 - Real-Time SSE Stream
       Klien SSE /api/finance/stream?role=KEPALA_DESA menerima event 'invoice_updated' untuk INV-20261209-8D6A3EB3 (status=PAID) secara real-time dalam ~12 ms.

=== RINGKASAN: 6/6 USE CASE PASS ===
```

---

## Kesimpulan

Seluruh alur fungsional inti SIUDES — mulai dari otorisasi RBAC (`401`/`403`), validasi payload (`422`), kalkulasi presisi `Decimal`, integrasi asinkron RabbitMQ (`unit-service` → `siudes.events` → `billing-worker`), pencegahan pembayaran ganda (`409 ALREADY_PAID`), konsolidasi laporan Kepala Desa, hingga dorongan real-time SSE (`invoice_updated`) melalui Nginx Gateway — telah terverifikasi **PASS (6/6)**.
