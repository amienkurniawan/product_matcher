# Arsitektur AI Product Matcher (Overview)

Dokumen ini merangkum rancangan lengkap pengembangan AI pencocokan produk (*functional product matching*) berdasarkan temuan nyata pada data sampel [`Sampel data/v6/`](../Sampel%20data/v6/).

---

## 1. Masalah yang Diselesaikan

Pada data sampel pengadaan (**Inaproc e-Katalog**):
- **`data_yang_dicari.xlsx`** (`Data Paket Produk`): 29 baris (**28 `produk_id` unik**) dari paket *"Pengadaan Mesin Pengolahan Sampah menjadi Energy Terbarukan (DOKA)"* (Kota Lhokseumawe, penyedia `ALABAMA SEJAHTERA`).
- **`data_yang_didapat.xlsx`**: 36.959 baris dari 3 sheet (`Transaksi Produk Sejenis 2025`, `Produk Sejenis Jabar < 20250909`, `TayangProduk Sejenis < 20250909`) dengan banyak duplikasi snapshot.

Pencarian berbasis penggalan kata (`LIKE '%nama%'`) menghasilkan banyak *false positive* karena:
1. **Nama produk yang dicari terlalu pendek/generik** (contoh: `MESIN PENGERING 1`, `PANEL SYSTEM`, `HOPPER`).
2. **Kata sama tetapi fungsi dan skala berbeda** (contoh: mesin pengering pengolahan sampah menarik mesin pengering baju LG / laundry / oven cat ruangan).
3. **Barang dan jasa tercampur** (contoh: `Jasa Maintenance (Perbaikan Mesin Driyer Control Panel)` dan `Pemasangan 1 Unit Panel Power AC`).
4. **Kategori Inaproc tidak selalu akurat** (contoh: jasa perbaikan panel pengering masuk ke kategori `Perlengkapan Alat Tulis > Alat Tulis Lainnya`).
5. **Noise teks & duplikasi snapshot** (boilerplate promosi, emoji, typo, dan snapshot harga/spesifikasi berulang untuk `produk_id` yang sama).

---

## 2. Alur Pipeline 5 Tahap

```mermaid
flowchart TD
    A["Input: data_yang_dicari.xlsx & data_yang_didapat.xlsx / Scraper Inaproc"] --> B["Tahap 1: Deduplikasi, Pembersihan Noise & Parsing Spesifikasi"]
    B --> C["Tahap 2: Functional Profiling (JSON: jenis, domain, fungsi, skala, material)"]
    C --> D["Tahap 3: Hybrid Retrieval (Function + Spec + Sparse/BM25 -> Top 50)"]
    D --> E["Tahap 4: Hard Filter, Soft Penalty & Cross-Encoder Reranking (-> Top 10)"]
    E --> F["Tahap 5: Grading, Alasan Kecocokan (LLM Judge) & Feedback Loop"]
    F --> G["Output: product_matches / Excel Review + Golden Test Set"]
```

---

## 3. Indeks Dokumentasi Per Tahap

| Tahap | Dokumen | Fokus Utama |
| :---: | :--- | :--- |
| 1 | [01_deduplikasi_dan_preprocessing.md](01_deduplikasi_dan_preprocessing.md) | Deduplikasi snapshot, pembersihan boilerplate promosi, normalisasi typo, ekstraksi spesifikasi regex |
| 2 | [02_functional_profiling_llm.md](02_functional_profiling_llm.md) | Skema JSON `functional_profile`, pengayaan konteks `nama_paket`, strategi rule-based (MVP) vs LLM |
| 3 | [03_hybrid_retrieval_qdrant.md](03_hybrid_retrieval_qdrant.md) | Multi-vector retrieval (Qdrant), model embedding multilingual, RRF, dan baseline TF-IDF/BM25 MVP |
| 4 | [04_filter_dan_reranking.md](04_filter_dan_reranking.md) | Filter `jenis_transaksi`, penalti skala, *price sanity flag*, dan cross-encoder reranker |
| 5 | [05_llm_judge_dan_evaluasi.md](05_llm_judge_dan_evaluasi.md) | Grading kecocokan, prompt LLM Judge, *golden test set*, metrik `Precision@K`/`MRR`/`NDCG`, human-in-the-loop |

---

## 4. Perbandingan MVP vs Target Produksi

| Komponen | Tahap MVP (`mvp/`) | Target Produksi (`backend/` + Docker) |
| :--- | :--- | :--- |
| Sumber data | Excel `Sampel data/v6/` | PostgreSQL + Scraper `katalog.inaproc.id` |
| Tahap 1 — Preprocessing | Script Python (`mvp/preprocess.py`) | Service ingestion + worker |
| Tahap 2 — Functional Profiling | Rule-based + kamus sinonim domain (`mvp/profiler.py`) | LLM structured output (cached JSONB di `products.functional_profile`) |
| Tahap 3 — Retrieval | Hybrid TF-IDF (word + char n-gram) + BM25 + concept overlap (NumPy) | Qdrant named vectors (`BAAI/bge-m3` / `multilingual-e5-base` + sparse) |
| Tahap 4 — Filter & Reranking | Hard filter `jenis_transaksi`, soft penalty `skala`, `price_flag` | Filter metadata Qdrant + `BAAI/bge-reranker-v2-m3` |
| Tahap 5 — Judge & Review | Rule-based grading + `match_reason` → Excel `mvp_matches_top10.xlsx` | LLM Judge Top 10 + tabel `product_matches` + UI review |

---

## 5. Cara Menjalankan MVP

Lihat panduan di [../mvp/README.md](../mvp/README.md) atau jalankan langsung:

```powershell
python -m mvp.run_mvp
```
