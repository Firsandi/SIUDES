# SIUDES — Sistem Informasi Unit Usaha Desa

**SIUDES (Sistem Informasi Unit Usaha Desa)** adalah aplikasi web terdistribusi berbasis arsitektur **microservices polyglot** dan **event-driven** untuk mendukung operasional Badan Usaha Milik Desa (BUMDes) di **Wilayah Jember**. SIUDES mengelola pencatatan pemakaian lintas unit usaha desa — **Air Bersih (`AIR`)**, **Pengelolaan Sampah (`SAMPAH`)**, dan **Sewa Alat dan Mesin Pertanian (`ALSINTAN`)** — hingga penerbitan tagihan otomatis, pelunasan kasir yang aman terhadap *race condition*, serta pemantauan keuangan real-time oleh Kepala Desa.

---

## Arsitektur Sistem (Polyglot & Event-Driven)

Seluruh layanan berjalan terisolasi dalam jaringan internal Docker (`siudes-net`) dengan pola *Database-per-Service*, *Service Discovery* via Docker DNS, serta gerbang tunggal melalui Nginx Reverse Proxy.

```text
                           +---------------------------------------+
                           |        Browser Pengguna (3 Role)      |
                           |  ADMIN_UNIT  |  KASIR  |  KEPALA_DESA |
                           +-------------------+-------------------+
                                               | HTTP / SSE (:8081)
                                               v
                   +-------------------------------------------------------+
                   |           Nginx API Gateway (siudes-nginx)            |
                   |  /             -> frontend:5173                       |
                   |  /api/unit/    -> unit-service:8000                   |
                   |  /api/finance/ -> finance-service:8001 (SSE no-buf)   |
                   +------+--------------------+--------------------+------+
                          |                    |                    |
               +----------+          +---------+                    +----------+
               v                     v                                         v
   +-----------------------+  +------------------------------+     +-------------------------+
   |   Frontend (Vue 3)    |  |   unit-service (PHP 8.3)     |     | finance-service (Python)|
   |   Vite + Tailwind CSS |  |   Master Tarif, Pelanggan &  |     | FastAPI + AsyncPG + SSE |
   |   siudes-frontend     |  |   Pencatatan Pemakaian Unit  |     | Pelunasan, Ringkasan &  |
   +-----------------------+  +------+----------------+------+     | Stream LISTEN/NOTIFY    |
                                     |                |            +-----+-------------+-----+
                         PDO pgsql   |                | AMQP 0-9-1       |             ^
                                     v                | (Publisher       | SQLAlchemy  | pg_notify
                         +-------------------+        |  Confirms,       | FOR UPDATE  | (channel:
                         |  db_siudes_unit   |        |  persistent)     v             |  siudes_
                         |  (PostgreSQL 16)  |        |        +-------------------+   |  invoice_
                         +-------------------+        |        | db_siudes_finance |---+  events)
                                                      v        |  (PostgreSQL 16)  |
                                       +---------------------------+    ^
                                       |  RabbitMQ (siudes-rabbitmq)|   | INSERT ... ON CONFLICT
                                       |  Exchange: siudes.events   |   | (event_id) DO NOTHING
                                       |  Key     : usage.recorded  |   | + manual_ack
                                       |  Queue   : finance.billing |   |
                                       |            .queue (durable)|   |
                                       +-------------+--------------+   |
                                                     | consume          |
                                                     v                  |
                                       +---------------------------+    |
                                       | billing-worker (Python)   +----+
                                       | pika Consumer (Idempotent)|
                                       +---------------------------+
```

### Teknologi Utama

| Komponen | Stack / Image | Tanggung Jawab Utama |
|---|---|---|
| **API Gateway** | Nginx (`nginx:alpine`) | Routing `/`, `/api/unit/`, dan `/api/finance/` (dengan `proxy_buffering off` untuk SSE) |
| **Frontend** | Vue 3, Vite, Tailwind CSS | Landing page & Workspace interaktif untuk 3 role (`ADMIN_UNIT`, `KASIR`, `KEPALA_DESA`) |
| **Unit Service** | PHP 8.3 (PDO PostgreSQL + AMQP 0-9-1 socket) | Master data tarif & pelanggan, pencatatan pemakaian unit, publish event `usage.recorded` |
| **Message Broker** | RabbitMQ 3.13 (`management-alpine`) | Pertukaran event asinkron tahan gagal (`siudes.events` → `finance.billing.queue`) |
| **Finance Service** | Python FastAPI, SQLAlchemy Async, `asyncpg`, `sse-starlette` | Daftar tagihan, pelunasan dengan *pessimistic locking* (`SELECT ... FOR UPDATE`), ringkasan keuangan, dan SSE real-time |
| **Billing Worker** | Python (`pika`, Pydantic `Decimal`) | Konsumsi event `usage.recorded`, pembuatan invoice idempoten (`UNIQUE(event_id)`), notifikasi `pg_notify` |
| **Database** | PostgreSQL 16 (`postgres:16-alpine`) | Isolasi *Database-per-Service*: `db_siudes_unit` dan `db_siudes_finance` |

---

## Panduan Instalasi & Menjalankan Sistem

### Prasyarat
- Docker Engine & Docker Compose (`docker compose` v2+)
- Python 3.10+ (untuk menjalankan skrip pengujian otomatis di host)
- `make` (opsional, untuk memanfaatkan pintasan pada `Makefile`)

### Langkah Menjalankan

1. **Salin konfigurasi environment (opsional — nilai default sudah disiapkan di `docker-compose.yml`):**
   ```bash
   cp .env.example .env
   ```

2. **Bangun image dan jalankan seluruh kontainer:**
   ```bash
   docker compose up -d --build
   # atau menggunakan Makefile:
   make up
   ```

3. **Jalankan migrasi skema dan seeder data awal (`db_siudes_unit`):**
   ```bash
   docker compose exec unit-service php artisan migrate
   docker compose exec unit-service php artisan db:seed
   # atau menggunakan Makefile:
   make migrate
   make seed
   ```
   > Seeder bersifat idempoten (`ON CONFLICT DO NOTHING`) dan mengisi 3 tarif unit (`AIR`: Rp 2.500/m³, `SAMPAH`: Rp 15.000/bulan, `ALSINTAN`: Rp 50.000/jam) serta 5 pelanggan contoh (`PLG-001` s.d. `PLG-005`). Tabel pada `db_siudes_finance` dibuat otomatis saat `finance-service` mulai berjalan.

4. **Akses layanan:**

   | Layanan | URL / Alamat | Keterangan |
   |---|---|---|
   | **Aplikasi Web & API Gateway (Utama)** | `http://localhost:8081` | Pintu masuk utama Frontend & seluruh endpoint `/api/*` |
   | **RabbitMQ Management UI** | `http://localhost:15672` | User/Pass default: `siudes` / `siudes123` |
   | **Unit Service (Direct)** | `http://localhost:8002` | Port host `${UNIT_PORT:-8002}` → kontainer `8000` |
   | **Finance Service (Direct)** | `http://localhost:8001` | FastAPI + Swagger UI (`/docs`) |
   | **PostgreSQL (Host)** | `localhost:5433` | User/Pass default: `siudes` / `siudes123` |

5. **Memantau log atau menghentikan sistem:**
   ```bash
   make logs   # docker compose logs -f --tail=50
   make down   # docker compose down
   ```

---

## Role Pengguna & Daftar Endpoint API

Autentikasi peran menggunakan header HTTP `X-User-Role` (dan parameter query `?role=` khusus untuk `EventSource` SSE). Permintaan tanpa header mengembalikan `401 Unauthorized`, sedangkan peran yang tidak berwenang mengembalikan `403 Forbidden`.

| Role | Hak Akses & Fungsi Utama |
|---|---|
| `ADMIN_UNIT` | Melihat master tarif & pelanggan, serta mencatat pemakaian unit usaha (`AIR`, `SAMPAH`, `ALSINTAN`) |
| `KASIR` | Melihat master data, daftar tagihan (`ALL` / `UNPAID` / `PAID`), ringkasan keuangan, serta melunasi tagihan |
| `KEPALA_DESA` | Memantau ringkasan pendapatan & piutang per unit, daftar tagihan, serta pembaruan real-time melalui SSE |

### Daftar Endpoint API (melalui `http://localhost:8081`)

| Layanan | Method & Endpoint | Role Diizinkan | Deskripsi |
|---|---|---|---|
| `unit-service` | `GET /api/unit/health` | Publik | Health check `unit-service` |
| `unit-service` | `GET /api/unit/master` | `ADMIN_UNIT`, `KASIR`, `KEPALA_DESA` | Daftar tarif unit usaha & daftar pelanggan |
| `unit-service` | `POST /api/unit/usage` | `ADMIN_UNIT` | Catat pemakaian unit, hitung total presisi, dan publish event `usage.recorded` (`201 Created`) |
| `finance-service` | `GET /api/finance/health` | Publik | Health check `finance-service` |
| `finance-service` | `GET /api/finance/invoices` | `KASIR`, `KEPALA_DESA` | Daftar tagihan (mendukung filter `?status=UNPAID` atau `?status=PAID`) |
| `finance-service` | `POST /api/finance/invoices/{invoice_code}/pay` | `KASIR` | Pelunasan tagihan dengan `SELECT ... FOR UPDATE` (`200 OK` atau `409 ALREADY_PAID`) |
| `finance-service` | `GET /api/finance/summary` | `KEPALA_DESA`, `KASIR` | Konsolidasi `total_revenue`, `total_unpaid`, dan rincian `by_unit` |
| `finance-service` | `GET /api/finance/stream` | `KEPALA_DESA`, `KASIR` | Server-Sent Events (`text/event-stream`, mendukung `?role=KEPALA_DESA`) untuk event `invoice_updated` |

---

## Cara Menjalankan Pengujian

Pastikan seluruh kontainer berjalan sehat (`docker compose ps`) dan seeder sudah dijalankan sebelum mengeksekusi pengujian.

1. **Pengujian Fungsional Black-Box End-to-End (`UC-01` s.d. `UC-06`):**
   ```bash
   python3 tests/blackbox/test_e2e_use_cases.py
   ```
2. **Pengujian Beban Campuran (Load Testing — 30 Virtual Users, 20 detik):**
   ```bash
   python3 tests/load/locustfile.py --host http://localhost:8081 --users 30 --duration 20
   # atau jika Locust CLI terpasang:
   locust -f tests/load/locustfile.py --headless -u 30 -r 10 -t 20s --host http://localhost:8081
   ```
3. **Pengujian Concurrency (Race Condition 20 Thread) & Fault Tolerance (Worker Crash Recovery):**
   ```bash
   python3 tests/load/test_resilience_and_concurrency.py
   ```

---

## Ringkasan Hasil Pengujian

### 1. Pengujian Fungsional Black-Box (`docs/testing-blackbox.md`)

| Hasil | Cakupan Skenario | Keterangan |
|---|---|---|
| **6 / 6 PASS (100%)** | `UC-01` s.d. `UC-06` | RBAC (`401`/`403`/`200`), validasi input (`422`), kalkulasi `Decimal`, pembuatan tagihan via RabbitMQ, proteksi bayar ulang (`409 ALREADY_PAID`), konsolidasi laporan Kepala Desa, dan SSE real-time (`~12 ms`). |

### 2. Pengujian Non-Fungsional (`docs/testing-performance.md`)

| Kategori Uji | Skenario | Hasil Aktual | Status |
|---|---|---|---|
| **Load Testing** | 30 virtual users simultan selama 20 detik lintas 3 role | **581 request**, **26.55 RPS**, **0.00% error rate** (p50 `17.32 ms`, `finance-service` p95 `< 29 ms`) | **PASS** |
| **Race Condition Kasir** | 20 thread paralel melunasi 1 invoice yang sama | **1× `200 OK`** vs **19× `409 ALREADY_PAID`** (`0` double payment, burst `346.88 ms`) | **PASS** |
| **Fault Tolerance (Crash Recovery)** | Hentikan `billing-worker`, kirim 5 transaksi, lalu hidupkan kembali | 5/5 `POST /api/unit/usage` tetap `201 Created`, seluruh **5/5 invoice pulih dalam `1.41 s`** (0 hilang, 0 duplikat) | **PASS** |

---

## Dokumentasi Terkait

- [Kontrak API & Skema Database](docs/contract.md)
- [Log Pengembangan V-Model (Devlog)](docs/devlog.md)
- [Laporan Pengujian Fungsional Black-Box](docs/testing-blackbox.md)
- [Laporan Pengujian Non-Fungsional (Load, Race Condition & Fault Tolerance)](docs/testing-performance.md)
- [Draft Artikel Ilmiah SIUDES](docs/draft-artikel-ilmiah.md)
- [Kerangka Slide Presentasi & Checklist Live Demo](docs/outline-ppt.md)
