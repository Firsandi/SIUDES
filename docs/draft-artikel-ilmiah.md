# Rancang Bangun Sistem Informasi Unit Usaha Desa (SIUDES) Berbasis Arsitektur Microservices Polyglot dan Event-Driven untuk BUMDes Wilayah Jember

**Ahmad Rafif Nandra U. (242410102018)¹, Ridho Rizky Prasetyo (242410102055)¹, Firsandi Andraw Febriansyah (242410102056)¹***

¹Program Studi Teknologi Informasi, Fakultas Ilmu Komputer, Universitas Jember  
*Email korespondensi: `firsandiandra@gmail.com`

---

## Abstrak

Badan Usaha Milik Desa (BUMDes) di wilayah Kabupaten Jember umumnya mengelola beberapa unit usaha sekaligus—seperti distribusi air bersih, pengelolaan sampah, dan penyewaan alat mesin pertanian (alsintan)—yang masih dicatat secara terpisah sehingga rentan terhadap ketidakkonsistenan tagihan, pembayaran ganda pada loket kasir, serta keterlambatan konsolidasi laporan keuangan bagi Kepala Desa. Penelitian ini merancang dan mengimplementasikan **SIUDES (Sistem Informasi Unit Usaha Desa)** menggunakan arsitektur **microservices polyglot** dan **event-driven** yang memisahkan layanan pencatatan unit usaha (`unit-service` berbasis PHP 8.3) dan layanan keuangan (`finance-service` serta `billing-worker` berbasis Python FastAPI), dengan antarmuka tunggal Vue 3 di balik Nginx API Gateway serta isolasi basis data (*Database-per-Service*) pada PostgreSQL 16. Pengembangan dilakukan mengikuti metodologi **SDLC V-Model** yang memetakan setiap tahapan perancangan langsung terhadap verifikasi dan validasi. Integrasi asinkron menggunakan RabbitMQ (`siudes.events`) dengan *publisher confirms*, *durable queue*, dan *idempotent consumer* (`INSERT ... ON CONFLICT (event_id) DO NOTHING`), pelunasan kasir diamankan melalui *pessimistic locking* (`SELECT ... FOR UPDATE`), serta pembaruan dasbor Kepala Desa disalurkan secara real-time melalui *Server-Sent Events* (SSE) berbasis PostgreSQL `LISTEN/NOTIFY`. Hasil pengujian fungsional *Black-Box* end-to-end menunjukkan kelulusan **6/6 skenario (100%)** dengan latensi SSE sekitar `12 ms`. Pengujian non-fungsional pada beban campuran 30 pengguna simultan selama 20 detik menghasilkan **581 permintaan** dengan throughput **26,55 RPS** dan **0,00% error rate** (p95 `finance-service` di bawah `29 ms`). Uji konkurensi pelunasan menggunakan 20 thread paralel pada satu tagihan membuktikan **0 pembayaran ganda** dengan rasio respons tepat **1× HTTP `200 OK` berbanding 19× HTTP `409 ALREADY_PAID`**, sementara uji *fault tolerance* saat penghentian `billing-worker` menunjukkan seluruh 5 transaksi tetap diterima (`201 Created`) dan otomatis pulih dalam **1,41 detik** tanpa kehilangan maupun duplikasi data.

**Kata Kunci:** BUMDes, Sistem Terdistribusi, Microservices Polyglot, Event-Driven Architecture, RabbitMQ, Pessimistic Locking, Server-Sent Events, V-Model.

---

## 1. Pendahuluan

Badan Usaha Milik Desa (BUMDes) merupakan pilar penting penguatan ekonomi lokal desa, termasuk di wilayah Kabupaten Jember yang memiliki karakteristik agraris dan kebutuhan layanan dasar masyarakat desa. Dalam operasional sehari-hari, satu BUMDes umumnya menjalankan beberapa unit usaha secara bersamaan, antara lain layanan distribusi air bersih berbasis pemakaian meter kubik (`m³`), layanan pengelolaan sampah berbasis iuran bulanan, serta penyewaan alat dan mesin pertanian (alsintan) berbasis durasi jam pemakaian. Keberagaman skema tarif dan ritme pencatatan lapangan tersebut menimbulkan kompleksitas tersendiri dalam tata kelola administrasi dan keuangan desa.

Pada praktik konvensional ataupun sistem monolitik sederhana, pencatatan lapangan oleh admin unit, penagihan oleh kasir, dan rekapitulasi laporan oleh Kepala Desa sering kali terfragmentasi atau terikat erat dalam satu proses sinkron. Kondisi ini memunculkan empat tantangan teknis utama: (1) ketergantungan tinggi antar modul sehingga gangguan pada modul penagihan dapat menghambat pencatatan operasional di lapangan; (2) risiko duplikasi tagihan ketika terjadi pengiriman ulang data transaksi; (3) potensi *race condition* dan pembayaran ganda (*double payment*) apabila dua permintaan pelunasan diproses secara bersamaan di loket kasir; serta (4) keterlambatan visibilitas laporan pendapatan dan piutang desa bagi Kepala Desa karena masih mengandalkan rekap manual atau pemuatan ulang halaman secara berkala.

Untuk menjawab permasalahan tersebut, penelitian ini membangun **SIUDES (Sistem Informasi Unit Usaha Desa)** dengan pendekatan **arsitektur terdistribusi polyglot dan event-driven**. Pemisahan domain operasional unit usaha dan domain keuangan ke dalam layanan mandiri yang terisolasi pada tingkat basis data memungkinkan skalabilitas independen, ketahanan terhadap kegagalan parsial (*fault tolerance*), serta jaminan integritas transaksi keuangan. Artikel ini memaparkan rancangan arsitektur, penerapan metodologi V-Model, implementasi mekanisme sinkronisasi dan konkurensi terdistribusi, serta evaluasi komprehensif melalui pengujian fungsional *Black-Box*, uji beban (*load testing*), uji *race condition*, dan uji pemulihan kegagalan (*crash recovery*).

---

## 2. Metode dan Materi

### 2.1 Penerapan SDLC V-Model

Pengembangan SIUDES menerapkan *Software Development Life Cycle* (SDLC) **V-Model** yang dibagi ke dalam empat fase terstruktur dari 19 November hingga 10 Desember 2026. Setiap artefak pada sisi kiri (spesifikasi, perancangan arsitektur, kontrak API, dan implementasi modul) dipasangkan langsung dengan tahapan verifikasi dan validasi pada sisi kanan:

1. **Fase 1 (Infrastruktur & Kontrak Sistem):** Penetapan kontrak API dan skema basis data terisolasi (`docs/contract.md`), orkestrasi kontainer Docker Compose, konfigurasi Nginx Reverse Proxy, serta *skeleton* layanan unit dan keuangan.
2. **Fase 2 (Integrasi Terdistribusi & Logika Inti):** Implementasi *publisher* AMQP 0-9-1 pada `unit-service`, *idempotent consumer* pada `billing-worker`, *pessimistic locking* pelunasan kasir, serta *Server-Sent Events* (SSE) berbasis PostgreSQL `LISTEN/NOTIFY`.
3. **Fase 3 (Antarmuka 3 Peran & Pengujian Fungsional):** Pengembangan SPA Vue 3 untuk peran `ADMIN_UNIT`, `KASIR`, dan `KEPALA_DESA`, dilanjutkan pengujian *Black-Box* end-to-end (`UC-01` s.d. `UC-06`).
4. **Fase 4 (Pengujian Non-Fungsional & Finalisasi):** Pengujian beban campuran (*load test*), pengujian *race condition* konkurensi, pengujian *crash recovery* worker, serta penyusunan dokumentasi akhir dan laporan ilmiah.

### 2.2 Desain Arsitektur Polyglot dan Isolasi Database-per-Service

SIUDES menerapkan arsitektur **polyglot microservices** agar tiap domain memanfaatkan ekosistem teknologi yang sesuai dengan karakteristik bebannya:

- **`unit-service` (PHP 8.3):** Bertanggung jawab atas domain operasional unit usaha (master tarif `AIR`, `SAMPAH`, `ALSINTAN`, master pelanggan `PLG-001` s.d. `PLG-005`, serta pencatatan pemakaian unit). Layanan ini terhubung melalui PDO PostgreSQL ke basis data terisolasi **`db_siudes_unit`** (tabel `unit_tariffs`, `customers`, dan `usage_records`) dan memublikasikan event `usage.recorded` ke RabbitMQ menggunakan socket TCP AMQP 0-9-1 secara native dengan fitur *publisher confirms* (`Confirm.Select`) dan pesan persisten (`delivery_mode=2`).
- **`finance-service` & `billing-worker` (Python FastAPI + AsyncPG + Pika):** Bertanggung jawab atas domain keuangan dan penagihan. Kedua komponen ini terhubung eksklusif ke basis data terisolasi **`db_siudes_finance`** (tabel `invoices` dan `payment_logs`). Seluruh perhitungan nominal moneter menggunakan tipe data presisi tetap (`Decimal` pada Python, aritmetika integer sen pada PHP, serta `NUMERIC(14,2)` pada PostgreSQL) guna menghindari galat pembulatan *floating-point*.
- **`frontend` (Vue 3 + Vite + Tailwind CSS):** Menyediakan antarmuka web responsif bergaya *bento grid* untuk tiga peran pengguna dengan kontrol akses berbasis peran (RBAC) melalui header HTTP `X-User-Role` (serta parameter `?role=` khusus untuk koneksi `EventSource` SSE).

Pola **Database-per-Service** ditegakkan secara ketat: `unit-service` tidak memiliki akses ke `db_siudes_finance`, dan `finance-service` tidak pernah membaca `db_siudes_unit`. Pertukaran data lintas domain sepenuhnya terjadi melalui pesan event asinkron.

### 2.3 Integrasi Event-Driven RabbitMQ dan Idempotent Consumer

Ketika `ADMIN_UNIT` mengirimkan permintaan `POST /api/unit/usage`, `unit-service` memvalidasi payload (`usage_amount > 0`), menghitung `total_amount`, membuat pengenal unik global `event_id` (UUID v4), menyimpan rekaman ke `usage_records` dalam transaksi PDO, dan menerbitkan pesan ke RabbitMQ pada *topic exchange* `siudes.events` (bersifat `durable=True`) dengan *routing key* `usage.recorded`. Transaksi basis data hanya di-*commit* setelah broker mengonfirmasi penerimaan pesan (*publisher confirms*).

Di sisi konsumen, `billing-worker` berlangganan pada antrean persisten `finance.billing.queue` dengan pengaturan `prefetch_count=1` dan validasi skema Pydantic `UsageRecordedEvent`. Untuk menjamin semantik *at-least-once delivery* tidak menghasilkan tagihan ganda apabila terjadi pengiriman ulang (*redelivery*), worker menjalankan kueri idempoten:

```sql
INSERT INTO invoices (invoice_code, event_id, customer_code, unit_type, usage_amount, tariff_rate, total_amount, status, issued_at)
VALUES (:invoice_code, :event_id, :customer_code, :unit_type, :usage_amount, :tariff_rate, :total_amount, 'UNPAID', :issued_at)
ON CONFLICT (event_id) DO NOTHING;
```

Pengakuan pesan (`basic_ack`) dilakukan secara manual hanya setelah `commit()` ke PostgreSQL berhasil. Apabila payload tidak valid secara struktural, pesan ditolak tanpa antre ulang (`basic_nack(..., requeue=False)`), sedangkan galat sementara basis data memicu antre ulang (`requeue=True`).

### 2.4 Pessimistic Locking pada Pelunasan Kasir

Untuk mencegah *race condition* dan pembayaran ganda pada endpoint `POST /api/finance/invoices/{invoice_code}/pay` (role `KASIR`), `finance-service` menerapkan penguncian baris tingkat basis data (*pessimistic locking*) menggunakan klausa `SELECT ... FOR UPDATE` (`with_for_update()` pada SQLAlchemy Async) di dalam satu blok transaksi atomik. Ketika beberapa permintaan pelunasan datang secara bersamaan untuk `invoice_code` yang sama, transaksi pertama mengunci baris tagihan, memeriksa status `UNPAID`, mengubahnya menjadi `PAID`, mencatat bukti ke `payment_logs` (dengan batasan `UNIQUE(invoice_id)`), lalu melakukan `commit()`. Transaksi lain yang menunggu kunci akan membaca status terbaru `PAID` dan langsung ditolak dengan kode status HTTP `409 Conflict` (`error.code = "ALREADY_PAID"`).

### 2.5 Service Discovery (Docker DNS + Nginx) dan Real-Time SSE via `LISTEN/NOTIFY`

Seluruh tujuh kontainer (`postgres`, `rabbitmq`, `unit-service`, `finance-service`, `billing-worker`, `frontend`, dan `nginx`) ditempatkan dalam jaringan bridge internal `siudes-net`. *Service discovery* internal ditangani oleh Docker Embedded DNS sehingga setiap layanan berkomunikasi menggunakan nama layanan (`postgres:5432`, `rabbitmq:5672`, `unit-service:8000`, `finance-service:8001`, `frontend:5173`) tanpa alamat IP statis. Di lapisan tepi, **Nginx Reverse Proxy** (port host `8081`) bertindak sebagai *Single Entry Point* yang meneruskan `/api/unit/`, `/api/finance/`, dan `/`, dengan konfigurasi `proxy_buffering off`, `proxy_cache off`, dan `proxy_read_timeout 86400s` pada blok `/api/finance/` agar koneksi *streaming* tidak terputus atau tertahan buffer.

Untuk pembaruan dasbor Kepala Desa secara real-time tanpa *polling*, baik `billing-worker` (saat invoice `UNPAID` baru terbentuk) maupun `finance-service` (saat invoice dilunasi menjadi `PAID`) memicu fungsi PostgreSQL `pg_notify('siudes_invoice_events', payload)` setelah transaksi di-*commit*. Endpoint `GET /api/finance/stream` (`sse-starlette` dengan interval heartbeat `ping=15` detik) membuka koneksi `asyncpg` yang menjalankan perintah `LISTEN siudes_invoice_events` dan langsung mendorong event `invoice_updated` berformat `text/event-stream` ke seluruh klien dasbor yang terhubung.

---

## 3. Hasil dan Diskusi

### 3.1 Implementasi Antarmuka 3 Peran Pengguna

Antarmuka web SIUDES dibangun menggunakan Vue 3 dan Tailwind CSS dengan halaman pendaratan informatif (`/`) dan ruang kerja terpadu (`/workspace`) yang menyediakan pengalih peran (`RoleSwitcher.vue`) untuk menyimulasikan alur kerja tiga pemangku kepentingan BUMDes:

1. **Admin Unit (`ADMIN_UNIT` — `UnitUsagePanel.vue`):** Mengambil data tarif dan pelanggan secara langsung dari `GET /api/unit/master`, menyediakan kalkulasi estimasi nominal secara real-time saat petugas memasukkan volume pemakaian, mengirimkan transaksi ke `POST /api/unit/usage`, serta menampilkan konfirmasi `event_id` dan riwayat pencatatan sesi.
2. **Loket Kasir (`KASIR` — `CashierPanel.vue`):** Menampilkan daftar tagihan dari `GET /api/finance/invoices` dengan filter status (`ALL`, `UNPAID`, `PAID`), tombol aksi **Lunasi Tagihan** menuju `POST /api/finance/invoices/{code}/pay`, serta penanganan konflik `409 ALREADY_PAID` dengan pemuatan ulang daftar secara otomatis.
3. **Dashboard Kepala Desa (`KEPALA_DESA` — `KadesDashboardPanel.vue`):** Menyajikan ringkasan total pendapatan lunas (`total_revenue`), total piutang berjalan (`total_unpaid`), rincian kontribusi per unit usaha (`AIR`, `SAMPAH`, `ALSINTAN`) dari `GET /api/finance/summary`, serta berlangganan aliran SSE `/api/finance/stream?role=KEPALA_DESA` sehingga metrik keuangan dan daftar tagihan terbaru terbarui seketika tanpa memuat ulang halaman.

### 3.2 Hasil Pengujian Fungsional Black-Box (`UC-01` s.d. `UC-06`)

Pengujian fungsional dilakukan secara otomatis menggunakan skrip `tests/blackbox/test_e2e_use_cases.py` terhadap gerbang `http://localhost:8081` pada tanggal 9 Desember 2026. Ringkasan hasil pengujian disajikan pada Tabel 1.

**Tabel 1.** Hasil Pengujian Fungsional Black-Box End-to-End SIUDES (`UC-01` s.d. `UC-06`)

| ID | Skenario Use Case | Aksi / Masukan Uji | Hasil Aktual | Status |
|---|---|---|---|---|
| **UC-01** | Akses Master Data & RBAC | `GET /api/unit/master` tanpa role, role tidak valid, dan `ADMIN_UNIT` | Tanpa role `401`, role tidak valid `403`, `ADMIN_UNIT` `200` (3 tarif & `PLG-001`..`PLG-005` lengkap) | **PASS** |
| **UC-02** | Pencatatan Pemakaian Unit | `POST /api/unit/usage` (`KASIR`, `usage_amount` `0`/`-5`, dan `PLG-001` `AIR` `12.5`) | `KASIR` `403`, input `<= 0` `422`, `ADMIN_UNIT` `201 Created` (`total_amount = 31250.00`, UUID v4) | **PASS** |
| **UC-03** | Pembuatan Tagihan Otomatis Worker | Polling `GET /api/finance/invoices?status=UNPAID` (`KASIR`) untuk `event_id` UC-02 | Terbentuk `INV-20261209-56B28DAD`, status `UNPAID`, `total_amount = 31250.00` | **PASS** |
| **UC-04** | Pelunasan Tagihan Kasir | `POST .../pay` oleh `ADMIN_UNIT`, lalu `KASIR`, lalu ulangi oleh `KASIR` | `ADMIN_UNIT` `403`, `KASIR` `200 OK` (`PAID` + `paid_at` UTC), bayar ulang `409 ALREADY_PAID` | **PASS** |
| **UC-05** | Konsolidasi Laporan Kepala Desa | Bandingkan `GET /api/finance/summary` (`KEPALA_DESA`) sebelum & sesudah UC-04 | `total_revenue` naik `+31250.00` (`38750.00 → 70000.00`), `total_unpaid` turun `-31250.00` (`85000.00 → 53750.00`) | **PASS** |
| **UC-06** | Real-Time SSE Stream | Langganan `/api/finance/stream?role=KEPALA_DESA` saat pelunasan `INV-20261209-8D6A3EB3` | Klien SSE menerima event `invoice_updated` (`status=PAID`) secara real-time dalam `~12 ms` | **PASS** |

Seluruh **6 dari 6 skenario (100%)** lulus tanpa kegagalan, mengonfirmasi bahwa kontrak API, otorisasi RBAC, integrasi asinkron RabbitMQ, presisi aritmetika desimal, dan mekanisme dorongan SSE bekerja sesuai spesifikasi.

### 3.3 Hasil Pengujian Beban Campuran (*Load Testing*)

Pengujian beban dijalankan melalui `tests/load/locustfile.py` dengan konfigurasi **30 virtual users simultan** selama **20 detik** (total waktu hingga permintaan *in-flight* tuntas `21,89 detik`, *think time* `0,20–0,80 detik`) pada beban campuran tiga peran. Hasil pengukuran tercantum pada Tabel 2.

**Tabel 2.** Metrik Pengujian Beban Campuran (30 Virtual Users, 20 Detik)

| Endpoint & Peran | Requests | Failures | Error Rate | RPS | Avg (ms) | p50 (ms) | p95 (ms) | Max (ms) |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| `POST /api/unit/usage` (`ADMIN_UNIT`) | 175 | 0 | 0,00% | 8,00 | 1776,72 | 1885,64 | 2267,41 | 2449,66 |
| `GET /api/finance/invoices` (`KASIR`) | 238 | 0 | 0,00% | 10,87 | 17,15 | 16,75 | 28,81 | 59,37 |
| `GET /api/finance/summary` (`KEPALA_DESA`) | 168 | 0 | 0,00% | 7,68 | 11,90 | 11,45 | 20,65 | 38,78 |
| **AGGREGATED TOTAL** | **581** | **0** | **0,00%** | **26,55** | **545,62** | **17,32** | **2153,41** | **2449,66** |

Hasil pengujian menunjukkan stabilitas tinggi dengan **0,00% error rate** (0 kegagalan dari 581 permintaan) dan throughput agregat **26,55 RPS** (p99 agregat `2305,52 ms`). Perbedaan karakter latensi antar layanan terlihat jelas dan selaras dengan desain arsitektur: `finance-service` yang menggunakan FastAPI asinkron dan `asyncpg` melayani permintaan baca sangat cepat (`p95 = 28,81 ms` untuk daftar tagihan dan `p95 = 20,65 ms` untuk ringkasan Kepala Desa). Sebaliknya, `POST /api/unit/usage` memiliki `p95 = 2267,41 ms` karena lingkungan pengembangan kontainer `unit-service` masih menjalankan *built-in server* PHP (`single-threaded`) sembari melakukan transaksi PostgreSQL dan menunggu *publisher confirms* sinkron dari RabbitMQ. Meskipun terjadi antrean latensi pada operasi tulis simultan, tidak ada satu pun transaksi yang gagal atau mengalami *timeout*.

### 3.4 Analisis Pengujian Konkurensi / *Race Condition* Kasir

Pengujian konkurensi dilakukan via `tests/load/test_resilience_and_concurrency.py` dengan menembakkan **20 permintaan paralel serentak** (`ThreadPoolExecutor(max_workers=20)` yang disinkronkan menggunakan `threading.Barrier(20)`) ke endpoint `POST /api/finance/invoices/INV-20261209-C45084DF/pay`. Hasil aktual menunjukkan:

- Tepat **1 permintaan** memperoleh respons **HTTP `200 OK`** (`status=PAID`, `paid_at=2026-12-09T12:38:40.306224Z`).
- Tepat **19 permintaan** lainnya memperoleh respons **HTTP `409 Conflict`** dengan kode galat `ALREADY_PAID`.
- **0 kesalahan tak terduga** dan **0 pembayaran ganda** pada basis data `db_siudes_finance`.
- Total durasi eksekusi 20 permintaan serentak (*burst*) adalah **`346,88 ms`** (rata-rata `316,90 ms`, p95 `325,95 ms`, maksimum `326,77 ms`).

Temuan ini membuktikan bahwa kombinasi `SELECT ... FOR UPDATE` dan batasan unik pada `payment_logs` efektif menjamin konsistensi atomik transaksi kasir di bawah persaingan akses tinggi.

### 3.5 Analisis *Fault Tolerance* dan Pemulihan Kegagalan (*Crash Recovery*)

Untuk menguji ketahanan terhadap kegagalan parsial, kontainer `billing-worker` dihentikan secara sengaja (`docker compose stop billing-worker`, selesai dalam `0,35 s`), lalu dikirimkan **5 transaksi** `POST /api/unit/usage` secara berurutan (`PLG-001` s.d. `PLG-005` untuk kombinasi `AIR`, `SAMPAH`, dan `ALSINTAN`). Seluruh **5/5 permintaan tetap berhasil** mengembalikan `201 Created` dengan latensi rata-rata **`123,25 ms`** (`p95 = 131,15 ms`, `max = 132,51 ms`), sementara pemeriksaan ke `finance-service` mengonfirmasi `0/5` invoice terbentuk selama worker mati karena seluruh pesan tertahan aman di antrean persisten `finance.billing.queue`.

Ketika `billing-worker` kembali dijalankan (`docker compose start billing-worker`, `0,35 s`), worker otomatis menyambung ulang ke RabbitMQ dan menguras seluruh antrean dalam **`1,06 detik`**, sehingga **total waktu pemulihan hanya `1,41 detik`**. Pemeriksaan akhir mengonfirmasi terbentuknya tepat **5/5 invoice unik** (`INV-20261209-444CD669`, `INV-20261209-6256445F`, `INV-20261209-7D8AD356`, `INV-20261209-5944F7D6`, `INV-20261209-C58D6FA0`) dengan **0 pesan hilang** dan **0 duplikasi**. Hal ini membuktikan keunggulan *decoupling* asinkron dalam menjaga ketersediaan layanan pencatatan lapangan meski subsistem penagihan mengalami gangguan sementara.

---

## 4. Kesimpulan

Sistem Informasi Unit Usaha Desa (**SIUDES**) berbasis arsitektur **microservices polyglot** (PHP 8.3, Python FastAPI, Vue 3) dan **event-driven** (RabbitMQ, PostgreSQL 16 terisolasi, Nginx API Gateway) telah berhasil dirancang, diimplementasikan, dan divalidasi mengikuti metodologi **SDLC V-Model**. Pengujian fungsional *Black-Box* mencapai kelulusan **6/6 skenario (100%)** termasuk pembaruan dasbor real-time SSE dalam `~12 ms`. Pengujian non-fungsional membuktikan sistem mampu melayani beban campuran 30 pengguna simultan dengan **26,55 RPS** dan **0,00% error rate**, mencegah *double payment* secara mutlak pada 20 transaksi konkuren (**1× `200 OK` vs 19× `409 ALREADY_PAID`**), serta memulihkan 5 transaksi tertunda pasca-kegagalan `billing-worker` dalam **1,41 detik** tanpa kehilangan maupun duplikasi data.

Sebagai pengembangan lanjutan menuju skala produksi, disarankan penggantian *built-in server* PHP pada `unit-service` dengan PHP-FPM atau Laravel Octane (Swoole/RoadRunner) untuk menekan latensi p95 operasi tulis, serta penerapan autentikasi berbasis JWT/OAuth2 terpusat menggantikan header simulasi peran.

---

## Daftar Pustaka

1. Newman, S. (2021). *Building Microservices: Designing Fine-Grained Systems* (2nd ed.). O'Reilly Media.
2. Richardson, C. (2018). *Microservices Patterns: With Examples in Java*. Manning Publications.
3. Kleppmann, M. (2017). *Designing Data-Intensive Applications: The Big Ideas Behind Reliable, Scalable, and Maintainable Systems*. O'Reilly Media.
4. Tanenbaum, A. S., & Van Steen, M. (2023). *Distributed Systems* (4th ed.). Maarten van Steen.
5. Sommerville, I. (2016). *Software Engineering* (10th ed.). Pearson Education.
6. RabbitMQ Team. (2024). *Reliability Guide & Publisher Confirms — RabbitMQ Documentation*. Broadcom / VMware. Tersedia di: https://www.rabbitmq.com/docs/reliability
7. PostgreSQL Global Development Group. (2024). *PostgreSQL 16 Documentation: Explicit Locking (`SELECT FOR UPDATE`) and `LISTEN`/`NOTIFY`*. Tersedia di: https://www.postgresql.org/docs/16/
8. Ramírez, S. (2024). *FastAPI Framework Documentation*. Tersedia di: https://fastapi.tiangolo.com/
9. Republik Indonesia. (2021). *Peraturan Pemerintah Nomor 11 Tahun 2021 tentang Badan Usaha Milik Desa (BUMDes)*. Lembaran Negara Republik Indonesia Tahun 2021 Nomor 21.
