# Product Matcher

Sistem pencocokan produk (*product matching*) berbasis teks/vektor dan gambar untuk membandingkan produk internal dengan katalog eksternal (misalnya **Inaproc**).

> **Status Proyek:** Infrastruktur **PostgreSQL (`pm_postgres`)**, **Qdrant (`pm_qdrant`)**, **pgAdmin 4 (`pm_pgadmin`)**, dan **FastAPI Backend (`pm_backend`)** sudah berjalan dan *healthy* dengan **18.079 produk** ter-index (hybrid multilingual + BM25). Proyek Scrapy (`inaproc_spider`) dan tahap Reranker / LLM Judge menjadi langkah berikutnya.

---

## Arsitektur & Daftar Service

Seluruh service berjalan di jaringan Docker bridge `pm_network` ([docker-compose.yml](docker-compose.yml)):

| Service | Container | Image / Build | Port Host | Fungsi |
| :--- | :--- | :--- | :--- | :--- |
| `postgres` | `pm_postgres` | `postgres:15-alpine` | `5433` (host) / `5432` (internal) | Relational DB, inisialisasi otomatis dari `db_init/init.sql` |
| `qdrant` | `pm_qdrant` | `qdrant/qdrant:v1.20.4` | `6333`, `6334` | Vector DB (REST & gRPC) + Dashboard bawaan |
| `pgadmin` | `pm_pgadmin` | `dpage/pgadmin4:latest` | `5050` | GUI web untuk melihat & mengelola PostgreSQL |
| `backend` | `pm_backend` | `./backend` (`python:3.10-slim`) | `8000` | REST API FastAPI + cache model HuggingFace (`/models_cache`) |
| `scraper` | `pm_scraper` | `./scraper` (`python:3.10-slim`) | - | Worker Scrapy (`scrapy crawl inaproc_spider`) |

---

## Struktur Direktori

```text
Product_matcher/
├── backend/
│   ├── app/
│   │   ├── config.py         # Konfigurasi env (pydantic-settings)
│   │   ├── db.py             # SQLAlchemy engine & session
│   │   ├── schemas.py        # Schema Pydantic v2
│   │   ├── services/
│   │   │   └── qdrant_service.py  # Hybrid search Qdrant (dense + BM25 RRF)
│   │   └── routers/
│   │       ├── health.py     # GET /health
│   │       ├── search.py     # POST /search
│   │       ├── products.py   # GET /products, GET /products/{id}
│   │       └── matches.py    # GET /matches, PATCH /matches/{id}, GET /stats
│   ├── Dockerfile
│   ├── main.py               # Entrypoint FastAPI + CORS
│   └── requirements.txt      # FastAPI + SQLAlchemy + qdrant-client + fastembed (ONNX)
├── scraper/
│   ├── Dockerfile
│   └── requirements.txt      # Scrapy + SQLAlchemy + Qdrant client
├── db_init/
│   └── init.sql              # Skema awal PostgreSQL, index, & trigger
├── docs/                     # Dokumentasi arsitektur AI 5 tahap
│   ├── 00_arsitektur_overview.md
│   ├── 01_deduplikasi_dan_preprocessing.md
│   ├── 02_functional_profiling_llm.md
│   ├── 03_hybrid_retrieval_qdrant.md
│   ├── 04_filter_dan_reranking.md
│   └── 05_llm_judge_dan_evaluasi.md
├── mvp/                      # Prototipe pipeline MVP (pure Python/NumPy/Pandas)
│   ├── config.py
│   ├── preprocess.py
│   ├── profiler.py
│   ├── matcher.py
│   ├── run_mvp.py
│   ├── load_to_postgres.py   # Loader idempotent hasil bersih MVP -> PostgreSQL
│   ├── qdrant_index.py       # Embedder multilingual + BM25 -> Qdrant (incremental)
│   ├── qdrant_search.py      # CLI hybrid semantic search (RRF) di Qdrant
│   ├── README.md
│   └── output/               # Hasil run MVP (Excel review, CSV, JSON, laporan MD)
├── Sampel data/v6/           # Data sampel Excel Inaproc
├── data/                     # Folder lokal (belum di-bind; Compose pakai named volumes)
├── .dockerignore
├── .env.example              # Template variabel environment
├── .gitignore
├── docker-compose.yml
└── README.md
```

---

## Cara Menjalankan Program

### 1. Prasyarat
- Docker Desktop / Docker Engine dengan Docker Compose v2.

### 2. Siapkan file `.env`
Salin template [.env.example](.env.example) menjadi `.env`, lalu sesuaikan kredensialnya:

```powershell
Copy-Item .env.example .env
```

Jika `.env` belum dibuat, `docker-compose.yml` menggunakan nilai fallback default (`admin` / `admin123` / `product_matcher_db`, pgAdmin `admin@example.com` / `admin123`).

### 3. (Opsional) Reuse image Qdrant lokal
Jika mesin Anda sudah memiliki image `qdrant/qdrant:latest` versi `v1.20.4`, beri tag lokal agar tidak perlu mengunduh ulang:

```powershell
docker tag qdrant/qdrant:latest qdrant/qdrant:v1.20.4
```

### 4. Jalankan layanan database & GUI *(siap pakai saat ini)*
Karena `backend` dan `scraper` belum memiliki kode aplikasi, jalankan layanan infrastruktur terlebih dahulu:

```powershell
docker compose up -d postgres qdrant pgadmin
```

Cek status container dan healthcheck:

```powershell
docker compose ps
```

### 5. Akses GUI Database

- **pgAdmin 4 (PostgreSQL GUI):** buka `http://localhost:5050`
  - Login menggunakan `PGADMIN_DEFAULT_EMAIL` dan `PGADMIN_DEFAULT_PASSWORD` dari `.env` (fallback: `admin@example.com` / `admin123`).
  - Daftarkan server PostgreSQL (*Register → Server*):
    - **Host name/address:** `postgres`
    - **Port:** `5432`
    - **Maintenance database:** `product_matcher_db` (atau sesuai `POSTGRES_DB`)
    - **Username:** `admin` (atau sesuai `POSTGRES_USER`)
    - **Password:** `admin123` (atau sesuai `POSTGRES_PASSWORD`)
- **Qdrant Dashboard (Vector DB GUI):** buka `http://localhost:6333/dashboard`

### 6. Menjalankan Backend API (`pm_backend`)

```powershell
docker compose up -d --build backend
```

- **Swagger Docs Interaktif:** `http://localhost:8000/docs`
- **Daftar Endpoint Utama:**

| Method | Endpoint | Fungsi |
| :---: | :--- | :--- |
| `GET` | `/health` | Cek koneksi PostgreSQL & Qdrant (`points_count`) |
| `GET` | `/stats` | Ringkasan jumlah produk, embedding, perusahaan, kategori, dan status/grade match |
| `POST` | `/search` | Pencarian semantik hybrid *open-domain* (Qdrant RRF + enrichment Postgres + `dedupe_by_name` + `price_flag`) |
| `GET` | `/products` | Daftar produk (filter `q`, `source_type`, `jenis_transaksi`, `skala`, `embedding_status`) |
| `GET` | `/products/{id}` | Detail lengkap produk termasuk `functional_profile` & `metadata_extra` |
| `GET` | `/matches` | Daftar hasil matching (`internal_product_id`, `status`, `match_grade`, `price_flag`, `min_score`) |
| `PATCH` | `/matches/{id}` | Review manual hasil matching (`approved` / `rejected` / `needs_review`, koreksi grade & `notes`) |

Contoh request `POST /search` (PowerShell):

```powershell
$body = @{
  query = "mesin pencacah limbah plastik"
  top_k = 5
  jenis_transaksi = "BARANG"
  query_price = 100000000
  dedupe_by_name = $true
} | ConvertTo-Json
Invoke-RestMethod -Uri "http://localhost:8000/search" -Method Post -ContentType "application/json" -Body $body
```

### Menjalankan Prototipe AI MVP (`Sampel data/v6`)

Dokumentasi arsitektur 5 tahap lengkap tersedia di [docs/00_arsitektur_overview.md](docs/00_arsitektur_overview.md). Untuk menjalankan MVP lokal tanpa GPU / API:

```powershell
python -m mvp.run_mvp
```

Output review disimpan di `mvp/output/mvp_matches_top10.xlsx` dan `mvp/output/mvp_report.md` (rincian di [mvp/README.md](mvp/README.md)).

Untuk memuat hasil bersih MVP ke PostgreSQL (`pm_postgres` di port host `POSTGRES_HOST_PORT`, default `5433`):

```powershell
python -m mvp.load_to_postgres
```

Untuk meng-index seluruh produk dari PostgreSQL ke Qdrant (`products_multilingual`, hybrid `dense` multilingual + `bm25` sparse, mode *incremental*):

```powershell
python -m mvp.qdrant_index --batch-size 64 --threads 4
```

Untuk menguji pencarian semantik hybrid bebas (Indonesia/Inggris, *open-domain*):

```powershell
python -m mvp.qdrant_search "mesin pencacah limbah plastik" --jenis BARANG --top-k 5
python -m mvp.qdrant_search "electrical control panel for waste recycling" --jenis BARANG --top-k 5
```

### Perintah Operasional Lainnya

```powershell
# Melihat log service tertentu
docker compose logs -f postgres
docker compose logs -f qdrant
docker compose logs -f pgadmin

# Validasi sintaks docker-compose.yml
docker compose config --quiet

# Menghentikan semua container (data tetap aman di named volumes)
docker compose down

# RESET total database (HATI-HATI: menghapus seluruh data volume & menjalankan ulang init.sql)
docker compose down -v
docker compose up -d postgres qdrant pgadmin
```

---

## Ringkasan Skema Database (`db_init/init.sql`)

- **`companies`** — data vendor/perusahaan (internal & eksternal).
- **`categories`** — kategori hierarkis (`parent_id`) dengan `normalized_name`.
- **`product_units`** — master satuan produk dengan `normalized_unit`.
- **`products`** — katalog produk internal & eksternal:
  - Constraint `CHECK (price >= 0)` dan `UNIQUE (source_type, external_product_id)`.
  - Kolom tracking sinkronisasi Qdrant: `qdrant_point_id`, `embedding_status` (default `'pending'`), `embedded_at`.
- **`product_images`** — URL gambar, path lokal, flag gambar utama, dan `image_hash` (untuk pencocokan/deduplikasi gambar).
- **`product_matches`** — pasangan hasil pencocokan produk internal vs eksternal beserta `text_score`, `image_score`, `combined_score`, `match_method`, `status`, dan `notes` (`UNIQUE` pasangan + `CHECK` produk tidak boleh sama).
- **Index & Trigger:** index pada foreign key serta kolom pencarian utama (`sku_or_part_number`, `brand`, `source_type`, `embedding_status`, `image_hash`, `normalized_name`, `status`), serta trigger `update_updated_at_column()` untuk `companies`, `products`, dan `product_matches`.

> **Catatan:** `db_init/init.sql` hanya dieksekusi otomatis oleh PostgreSQL saat volume `pg_data` masih kosong (inisialisasi pertama kali).

---

## Riwayat Perubahan (Changelog)

### 2026-12-30 — Implementasi Backend FastAPI (`pm_backend`)
- **`backend/requirements.txt`:** memperbarui dependensi ke stack ringan & selaras dengan Qdrant `v1.20.4` (`fastapi>=0.115.0`, `qdrant-client>=1.16.0`, `fastembed>=0.7.0`, tanpa PyTorch berat).
- **`docker-compose.yml`:** menambahkan bind mount `./data/model_cache:/models_cache` agar container me-reuse cache model lokal tanpa download ulang, env `QDRANT_COLLECTION`/`EMBEDDING_MODEL_NAME`/`SPARSE_MODEL_NAME`/`FASTEMBED_CACHE_PATH`, dan `healthcheck` `/health`.
- **`backend/main.py` & `backend/app/`:** mengimplementasikan API modular (`health`, `search`, `products`, `matches`, `stats`) beserta `dedupe_by_name` dan perhitungan `price_flag` otomatis pada `POST /search`.
- **Verifikasi:** `pm_backend` berhasil di-build, berstatus **`healthy`**, dan seluruh endpoint (`/health`, `/stats`, `/products`, `/matches`, `PATCH /matches/{id}`, `POST /search`) teruji normal.

### 2026-12-30 — Indexing Hybrid Multilingual ke Qdrant (`pm_qdrant`)
- Memasang **`qdrant-client==1.21.0`** (selaras dengan server Qdrant `1.20.4`) dan **`fastembed==0.10.0`** (ONNX CPU quantized, ringan tanpa PyTorch).
- **`mvp/qdrant_index.py`:** membuat collection **`products_multilingual`** (`dense` 384-dim cosine menggunakan `sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2` + sparse **`Qdrant/bm25`**), payload index (`source_type`, `jenis_transaksi`, `skala`, `konsep_fungsi`), cache model di `data/model_cache/`, length-sorted batching, dan sinkronisasi status kembali ke PostgreSQL (`embedding_status='done'`, `qdrant_point_id`, `embedded_at`).
- **`mvp/qdrant_search.py`:** menambahkan CLI pencarian semantik hybrid **RRF** (*Reciprocal Rank Fusion*) lintas bahasa (Indonesia/Inggris) dengan filter metadata `source_type` dan `jenis_transaksi`.
- **Hasil indexing penuh:** **`18.079 / 18.079`** produk (`28 internal_query` + `18.051 external_inaproc`) berhasil masuk ke Qdrant (`1600.6` detik di CPU `i7-7700HQ`, 0 error).

### 2026-12-30 — Pemuatan Data Bersih MVP ke PostgreSQL & Perbaikan Parser Harga
- **`docker-compose.yml` & `.env.example`:** mengubah mapping port host `pm_postgres` menjadi `${POSTGRES_HOST_PORT:-5433}:5432` untuk menghindari bentrok port `5432` dengan container PostgreSQL lain (`ekatalog_db`); koneksi internal antar container (`pm_pgadmin`, `pm_backend`, `pm_scraper`) tetap `postgres:5432`.
- **`db_init/init.sql`:** memperluas skema secara *idempotent* (aman untuk init baru maupun migrasi volume existing): menambah kolom `clean_description`, `jenis_transaksi`, `skala`, `konsep_fungsi TEXT[]`, `functional_profile JSONB`, `metadata_extra JSONB`, constraint `CHECK`/`UNIQUE`, index GIN, serta kolom skor & alasan (`rank_position`, `function_score`, `spec_score`, `bm25_score`, `penalty`, `price_ratio`, `price_flag`, `match_grade`, `match_reason`) di `product_matches`.
- **`mvp/preprocess.py`:** memperbaiki `safe_float()` untuk mengekstrak **median harga per wilayah** pada format multi-provinsi Inaproc (`"Nama Provinsi: ... Harga: ..."`), yang sebelumnya tergabung menjadi angka overflow (`> 10^13`) pada 632 produk.
- **`mvp/load_to_postgres.py`:** menambahkan loader idempotent (`ON CONFLICT DO UPDATE`) untuk memuat `companies` (6.177), `product_units` (31), `categories` (464), `products` (28 `internal_query` + 18.051 `external_inaproc`), dan `product_matches` (280) ke `pm_postgres`.

### 2026-12-28 — Dokumentasi Arsitektur AI 5 Tahap & MVP Pipeline
- Menambahkan dokumentasi lengkap per tahap di [`docs/`](docs/00_arsitektur_overview.md):
  - `00_arsitektur_overview.md` — diagnosis data sampel, diagram pipeline Mermaid, perbandingan MVP vs produksi.
  - `01_deduplikasi_dan_preprocessing.md` — deduplikasi snapshot, pembersihan boilerplate, regex spesifikasi.
  - `02_functional_profiling_llm.md` — skema JSON `functional_profile`, pengayaan konteks `nama_paket`, prompt LLM.
  - `03_hybrid_retrieval_qdrant.md` — named vectors Qdrant, rekomendasi model multilingual, RRF, dan baseline MVP.
  - `04_filter_dan_reranking.md` — hard filter `jenis_transaksi`, penalti skala, `price_flag`, cross-encoder reranker.
  - `05_llm_judge_dan_evaluasi.md` — grading kecocokan, LLM Judge, golden test set, metrik `Precision@K`/`MRR`/`NDCG`, feedback loop.
- Menambahkan implementasi prototipe MVP di [`mvp/`](mvp/README.md) (`config.py`, `preprocess.py`, `profiler.py`, `matcher.py`, `run_mvp.py`) yang telah diuji pada `Sampel data/v6/`:
  - Deduplikasi kandidat: **36.959 baris → 18.051 produk unik (-51,2%)**.
  - Klasifikasi `jenis_transaksi` & `skala`, penyaringan noise (`JASA_*`, `SEWA`, konflik domain), dan laporan Top-10 ke `mvp/output/mvp_matches_top10.xlsx`.

### 2026-12-22 — Dokumentasi
- Menambahkan `README.md` berisi ringkasan arsitektur, skema database, panduan menjalankan program, dan riwayat perubahan.

### Commit `8595e1d` (`update perbaikan`)
- **`docker-compose.yml`:**
  - Mem-pin image Qdrant dari `qdrant/qdrant:latest` ke `qdrant/qdrant:v1.20.4` sesuai versi image lokal.
  - Menambahkan service **`pgadmin`** (`dpage/pgadmin4:latest`, port `5050:80`, named volume `pgadmin_data`, `depends_on: postgres service_healthy`).
- **`backend/Dockerfile`:** mengubah `COPY /requirements.txt .` menjadi relatif `COPY requirements.txt .`.
- **`scraper/Dockerfile`:** menghapus `gcc` (redundan dengan `build-essential`) dan menghapus `--extra-index-url` PyTorch yang sudah tidak dipakai scraper.
- **`backend/requirements.txt`:** mengembalikan dependensi AI/vector search (`qdrant-client==1.7.3`, `sentence-transformers==2.3.1`, `torch==2.1.2`, `pillow==10.2.0`, `requests==2.31.0`, `numpy==1.26.3`, `ImageHash==4.3.1`) dengan format `--extra-index-url` terpisah di baris 1.
- **`scraper/requirements.txt`:** menambahkan pin `numpy==1.26.3` agar selaras dengan backend dan menghindari instalasi `numpy 2.x`.
- **`db_init/init.sql`:** menambahkan fungsi & trigger auto-update `updated_at`, constraint `CHECK (price >= 0)` dan `UNIQUE (source_type, external_product_id)`, kolom tracking sinkronisasi Qdrant, tabel `product_matches`, serta index pencarian/join.
- **`.gitignore`:** diisi aturan ignore untuk `.env`, cache Python, `.venv/`, `data/`, log, `.scrapy/`, IDE, dan file OS.
- **`.dockerignore`:** diisi aturan exclude build context Docker.
- **`.env.example`:** diisi template variabel `POSTGRES_*`, `PGADMIN_DEFAULT_*`, `QDRANT_*`, dan `HF_HOME`.

### Commit `29c61f6` (`update`)
- **`docker-compose.yml`:** memperbaiki healthcheck `qdrant` menjadi `timeout 2 bash -c 'true >/dev/tcp/127.0.0.1/6333'` (karena `curl` tidak tersedia di image Qdrant dan `/dev/tcp` membutuhkan `bash`).
- **`backend/requirements.txt`:** melengkapi baris `--extra-index-url https://download.pytorch.org/whl/cpu`.

### Commit `08d8899` (`first commit`)
- Inisialisasi struktur proyek (`backend/`, `scraper/`, `db_init/init.sql`, `docker-compose.yml`, dan file kosong `.gitignore`, `.dockerignore`, `.env.example`, `backend/main.py`).
- Menghapus file `.env` dari tracking Git dan menggantinya dengan `.env.example`.

---

## Catatan Teknis & Langkah Berikutnya

- **Kode aplikasi belum dibuat:** isi `backend/main.py` (minimal endpoint `/health` untuk cek koneksi PostgreSQL & Qdrant) dan proyek Scrapy (`scrapy.cfg` + spider `inaproc_spider`) di `scraper/`.
- **Healthcheck `backend`:** tambahkan `healthcheck` di `docker-compose.yml` setelah endpoint `/health` tersedia.
- **`.dockerignore` per build context:** karena `docker-compose.yml` memakai `context: ./backend` dan `context: ./scraper`, Docker hanya membaca `.dockerignore` di dalam masing-masing folder tersebut (bukan di root). Salin ke `backend/.dockerignore` dan `scraper/.dockerignore` jika ingin aktif saat build.
- **Kompatibilitas Qdrant:** server `qdrant/qdrant:v1.20.4` terpaut cukup jauh dari `qdrant-client==1.7.3`; pantau kompatibilitas API saat mulai menguji koneksi dari backend/scraper.
- **Pengujian build backend/scraper:** `docker compose build` untuk dependensi AI terbaru di `backend/requirements.txt` belum diuji ulang setelah perubahan terakhir.
- **Volume data:** Compose menggunakan *named volumes* (`pg_data`, `qdrant_storage`, `model_cache`, `pgadmin_data`), sehingga folder lokal `./data/` saat ini tidak terpakai.
