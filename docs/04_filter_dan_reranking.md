# Tahap 4 — Hard Filter, Soft Penalty, dan Reranking

Retrieval semantik memiliki *recall* tinggi tetapi kadang masih meloloskan produk dengan kata mirip namun konteks transaksi atau skalanya salah. Tahap ini menyaring *false positive* secara sistematis.

---

## 1. Hard Filter: `jenis_transaksi`

Jika query merupakan pengadaan **`BARANG`**, kandidat yang terdeteksi sebagai:
- `JASA_PERBAIKAN` (mis. *"Jasa Maintenance Perbaikan Mesin..."*, *"Servis..."*, *"Overhaul..."*)
- `JASA_PEMASANGAN` (mis. *"Pemasangan 1 Unit Panel Power AC..."*, *"Instalasi..."*)
- `SEWA` (mis. *"Sewa Kendaraan Keperluan Khusus..."*, *"Rental..."*)
- `JASA_LAINNYA` (mis. *"Jasa Sosialisasi..."*, *"Jasa Pengiriman..."*)

langsung **dipisahkan** dari Top-K utama (di MVP dicatat di sheet `Filtered Out Noise` agar tetap bisa diaudit dan diverifikasi tidak ada salah buang).

> **Penting:** filter ini **tidak bergantung** pada kolom `kategori_lv1/2/3` Inaproc karena di data sampel terbukti banyak penyedia salah mengisi kategori.

---

## 2. Soft Penalty: Ketidaksesuaian `skala` & Domain

Tidak semua ketidakcocokan bersifat hitam-putih, sehingga digunakan penalti skor (bukan dibuang diam-diam):
- **Query `industri` vs kandidat `rumah_tangga` / `laundry`:** penalti besar (contoh: `Mesin Pengering LG RV10VHP4W` / alat pengering baju untuk query `MESIN PENGERING 1`).
- **Query punya `konsep_fungsi` spesifik vs kandidat beda konsep:** penalti sedang–besar agar mesin yang jelas beda fungsi (mis. `pengering_pakaian` vs `pengering_industri`) turun ke bawah.

---

## 3. Sanity-Check Rasio Harga (`price_flag`)

Dalam kasus analisis/audit pengadaan, **harga kandidat TIDAK boleh menjadi filter pembuangan keras**, karena selisih harga yang besar justru sering menjadi temuan yang dicari. Sebagai gantinya diberikan **flag peringatan**:

| Nilai `price_flag` | Kondisi (`harga_kandidat / harga_query`) | Makna Analitis |
| :--- | :--- | :--- |
| `HARGA_KOSONG` | Harga kandidat kosong / `<= 0` | Tidak dapat dibandingkan secara harga |
| `WAJAR` | `0.25x` s.d. `3.0x` | Rentang harga sebanding |
| `CEK_JAUH_LEBIH_RENDAH` | `< 0.25x` | Kemungkinan beda kapasitas, sparepart/aksesoris, **atau** potensi pembanding jauh lebih murah |
| `CEK_JAUH_LEBIH_TINGGI` | `> 3.0x` | Kemungkinan kapasitas jauh lebih besar atau bundling paket |

---

## 4. Cross-Encoder Reranker (Tahap Lanjutan Produksi)

Setelah daftar kandidat menyusut ke **Top 50**:
- Jalankan model **cross-encoder multilingual**, misalnya **`BAAI/bge-reranker-v2-m3`**.
- Input berupa pasangan teks: `(query_function_text + query_spec, candidate_function_text + candidate_spec)`.
- Berbeda dari *bi-encoder* (embedding terpisah), *cross-encoder* membaca query dan kandidat bersamaan sehingga jauh lebih akurat membedakan fungsi yang mirip namun berbeda peruntukan.
- Ambil **Top 10–15** terbaik untuk masuk ke Tahap 5.
