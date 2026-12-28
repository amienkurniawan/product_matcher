# Tahap 3 — Hybrid Multi-Vector Retrieval (Qdrant & MVP)

Tahap ini bertujuan mengambil **Top 50 kandidat** paling relevan secara semantik maupun leksikal (*high recall*) tanpa ketergantungan pada pencocokan substring `LIKE '%penggalan%'`.

---

## 1. Desain Target Produksi di Qdrant

Setiap titik (*point*) mewakili **1 `produk_id` unik** dan menyimpan 3 vektor bernama (*named vectors*):

| Nama Vector | Sumber Teks | Tujuan |
| :--- | :--- | :--- |
| `function_vec` (dense) | `function_text` (domain + fungsi + material + skala) | Menangkap kesamaan fungsi meski nama berbeda |
| `spec_vec` (dense) | `spec_text` (`nama_produk` + spesifikasi bersih) | Menangkap detail teknis & istilah khusus |
| `sparse_vec` (BM25 / sparse) | Tokenisasi `nama_produk` + model/angka (`20kva`, `rd600`, `lde65`) | Menjaga presisi kode tipe, kapasitas, dan merek |

### Rekomendasi Model Embedding (Multilingual)
Data Inaproc mencampur Bahasa Indonesia dan istilah teknis Inggris (*Rotary Dryer*, *Extruder*, *Scrapper*, *Pyrolysis*):
- **`BAAI/bge-m3`** *(rekomendasi utama)*: menghasilkan dense + sparse sekaligus, mendukung konteks panjang (8192 token), kualitas tinggi untuk istilah teknis lintas bahasa.
- **`intfloat/multilingual-e5-base` / `small`**: opsi lebih ringan jika berjalan murni di CPU.

### Penggabungan Skor (*Hybrid Fusion*)
Gunakan **Reciprocal Rank Fusion (RRF)** atau penjumlahan terbobot:
```text
retrieval_score = 0.50 * function_score + 0.30 * spec_score + 0.20 * lexical_score
```
*(Catatan: pada Qdrant, sertakan payload metadata `jenis_transaksi`, `skala`, `konsep_fungsi`, `harga`, `source_sheets` agar bisa langsung difilter saat query.)*

---

## 2. Implementasi Tahap MVP (`mvp/matcher.py`)

Agar MVP dapat langsung dijalankan cepat tanpa mengunduh model PyTorch/HuggingFace besar, retrieval menggunakan implementasi **pure NumPy** yang meniru arsitektur hybrid 3 sinyal di atas:

1. **`function_score`:** cosine similarity TF-IDF pada `function_text` + **concept overlap (Jaccard / hit ratio)** pada `konsep_fungsi` kanonik lintas sinonim Indonesia–Inggris.
2. **`spec_score`:** cosine similarity TF-IDF gabungan **word n-gram (1–2)** dan **char n-gram (3–5)** — tahan terhadap typo ringan (*"driyer"* vs *"dryer"*, *"incenerator"* vs *"incinerator"*) dan kode tipe (`20kva`).
3. **`bm25_score`:** skor BM25 (dinormalisasi 0–1 per query) untuk menangkap kecocokan token penting dan angka spesifikasi.

> **Upgrade path ke Qdrant + `sentence-transformers`:** antarmuka skor tetap sama (`function_score`, `spec_score`, `bm25_score`). Saat `backend/` terintegrasi penuh, cukup ganti encoder TF-IDF dengan encoder dense multilingual (`bge-m3` / `multilingual-e5-base`) dan simpan ke collection Qdrant `products_functional`.
