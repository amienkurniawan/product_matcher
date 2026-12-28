# MVP Functional Product Matcher

Implementasi prototipe cepat dari pipeline 5 tahap yang didokumentasikan di [`../docs/`](../docs/00_arsitektur_overview.md). Dirancang agar **langsung berjalan lokal** menggunakan `pandas`, `openpyxl`, dan `numpy` tanpa perlu mengunduh model PyTorch/HuggingFace besar terlebih dahulu.

## Struktur Modul

| File | Tahap | Fungsi |
| :--- | :---: | :--- |
| `config.py` | - | Path data, bobot skor, normalisasi typo, kamus konsep fungsi & material, regex boilerplate |
| `preprocess.py` | Tahap 1 | Deduplikasi snapshot per `produk_id`, pembersihan `spesifikasi_produk`, parser spesifikasi regex |
| `profiler.py` | Tahap 2 | Rule-based `functional_profile` (JSON: `jenis_transaksi`, `konsep_fungsi`, `domain_industri`, `fungsi_utama`, `skala`) |
| `matcher.py` | Tahap 3–5 | Hybrid retrieval (TF-IDF word/char + BM25 + concept overlap), hard filter jasa/sewa, soft penalty skala, `price_flag`, grading & `match_reason` |
| `run_mvp.py` | CLI | Menjalankan pipeline penuh pada `Sampel data/v6/` dan mengekspor laporan Excel/CSV/JSON/Markdown |

## Cara Menjalankan

Dari root repository (`Product_matcher/`):

```powershell
python -m mvp.run_mvp
```

## Output (`mvp/output/`)

- `mvp_matches_top10.xlsx` — workbook review dengan 4 sheet:
  - `Summary` (statistik deduplikasi, distribusi jenis transaksi, dan distribusi `match_grade`)
  - `Top 10 Matches` (10 kandidat teratas untuk tiap produk yang dicari beserta skor & alasan)
  - `Filtered Out Noise` (sampel kandidat `JASA_*`, `SEWA`, atau konflik domain yang dipisahkan)
  - `Query Profiles` (28 produk query beserta hasil `functional_profile`)
- `mvp_report.md` — ringkasan otomatis dan cuplikan Top-3 untuk produk kunci.
- `clean_queries.csv` & `clean_queries.json` — produk query bersih + profil fungsi JSON.
- `clean_candidates.csv` — produk kandidat unik bersih + spesifikasi hasil parsing + profil fungsi.
