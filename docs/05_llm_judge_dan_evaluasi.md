# Tahap 5 — Grading Kecocokan, LLM Judge, dan Evaluasi

Tahap akhir mengubah skor angka menjadi keputusan yang **mudah dibaca, dapat diaudit manusia, dan terus membaik lewat feedback**.

---

## 1. Kategori Grade Kecocokan (`match_grade`)

Setiap pasangan `(produk_dicari, produk_kandidat)` diberi salah satu label:

| `match_grade` | Kriteria | Tindak Lanjut |
| :--- | :--- | :--- |
| `COCOK_LANGSUNG` | Konsep fungsi sama, domain/skala selaras, skor gabungan tinggi | Kandidat pembanding utama |
| `FUNGSI_SEJENIS` | Fungsi inti sama, namun beda kapasitas/spesifikasi atau info konteks terbatas | Perlu cek kapasitas & spek detail |
| `KOMPONEN_TERKAIT` | Komponen/aksesoris/mesin pendukung dalam domain serupa | Referensi sekunder, jangan disamakan langsung |
| `TIDAK_COCOK` | Beda fungsi, beda peruntukan (`pakaian` vs `industri`), atau `jasa`/`sewa` | Dikeluarkan dari perbandingan harga |

---

## 2. Format LLM Judge (Target Produksi — Top 10 saja)

Karena hanya dijalankan pada **Top 10 kandidat per query** (untuk 28 query hanya 280 panggilan ringan), LLM dapat menilai secara presisi dan menghasilkan alasan audit:

```json
{
  "match_grade": "FUNGSI_SEJENIS",
  "skor_fungsi": 82,
  "alasan": "Sama-sama mesin pengering skala industri (rotary dryer), namun kandidat ditujukan untuk bahan pakan ikan sehingga perlu verifikasi kesesuaian material plastik/sampah dan kapasitas."
}
```

Pada **Tahap MVP (`mvp/matcher.py`)**, `match_grade` dan `match_reason` dihasilkan secara deterministik dari kecocokan konsep fungsi, jenis transaksi, skala, kesamaan spesifikasi, dan `price_flag`.

---

## 3. Evaluasi & *Golden Test Set*

Gunakan 28 produk unik dari `data_yang_dicari.xlsx` sebagai **golden test set** awal:
1. Review manual sheet `Top 10 Matches` pada output `mvp/output/mvp_matches_top10.xlsx`.
2. Beri label kebenaran (`0 = tidak cocok`, `1 = komponen/sejenis`, `2 = cocok langsung`).
3. Bandingkan hasil AI terhadap hasil pencarian lama (penggalan kata) memakai metrik:
   - **`Precision@5` / `Precision@10`**: proporsi hasil relevan pada 5 atau 10 urutan teratas.
   - **`MRR` (*Mean Reciprocal Rank*)**: seberapa tinggi posisi hasil relevan pertama muncul.
   - **`NDCG@10`**: mengukur kualitas *urutan* ranking dengan bobot gradasi (`0/1/2`).

---

## 4. Feedback Loop (*Human-in-the-Loop*)

Di tahap integrasi database (`db_init/init.sql`), hasil review manusia disimpan ke tabel `product_matches`:
- `status`: `pending` → `approved` / `rejected` / `needs_review`.
- `notes`: alasan koreksi (mis. *"Kapasitas hanya 50 kg/jam, terlalu kecil"*).
- Koreksi terkumpul dipakai untuk:
  1. Memperkaya kamus sinonim & aturan domain di `profiler.py`.
  2. Menyempurnakan prompt `Function Profiler` & `LLM Judge`.
  3. Menjadi dataset *fine-tuning* reranker/embedding setelah terkumpul ratusan–ribuan pasangan berlabel.
