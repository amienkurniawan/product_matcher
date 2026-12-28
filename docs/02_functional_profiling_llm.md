# Tahap 2 — Functional Profiling (Pengayaan Konteks & Fungsi Produk)

Tahap ini mengubah nama produk pendek dan deskripsi bebas menjadi **profil fungsi terstruktur** agar AI membandingkan *kegunaan* produk, bukan sekadar kecocokan potongan kata.

---

## 1. Skema JSON `functional_profile`

Format yang sama digunakan untuk **query** maupun **kandidat**:

```json
{
  "jenis_transaksi": "BARANG",
  "objek_utama": "mesin pengering",
  "konsep_fungsi": ["pengering_industri"],
  "domain_industri": "pengolahan sampah / daur ulang plastik",
  "fungsi_utama": "mengeringkan cacahan plastik atau sampah sebelum proses pelelehan/pirolisis",
  "material_input": ["plastik", "sampah"],
  "skala": "industri",
  "kapasitas": "500 kg/jam",
  "daya": null
}
```

### Nilai Standar untuk Field Kategorikal
- **`jenis_transaksi`:** `BARANG` | `JASA_PERBAIKAN` | `JASA_PEMASANGAN` | `JASA_LAINNYA` | `SEWA`
- **`skala`:** `industri` | `komersial` | `rumah_tangga` | `tidak_diketahui`
- **`konsep_fungsi`:** label kanonik lintas bahasa (Indonesia + Inggris), contoh:
  - `penghancur_plastik` (*shredder*, *crusher*, *pencacah*, *penghancur*)
  - `pemotong_plastik` (*cutter*, *pemotong*, *slitter*)
  - `pencuci_plastik` (*washer*, *pencuci*, *cleaning line*)
  - `pengering_industri` (*rotary dryer*, *pengering plastik*, *pengering sampah*, *oven pengering*)
  - `pengering_pakaian` (*dryer baju*, *laundry*, *tumble dryer*, *heat pump dryer*)
  - `peleleh_ekstruder` (*extruder*, *biji plastik*, *pelletizer*, *peleleh*)
  - `pirolisis` (*pyrolysis*, *reaktor pirolisis*)
  - `incinerator` (*insinerator*, *pembakar sampah*, *scrubber*, *pencucian asap*)
  - `conveyor` (*conveyor*, *belt conveyor*, *screw conveyor*, *scraper conveyor*, *ban berjalan*)
  - `hopper` (*hopper*, *feeder*, *corong umpan*)
  - `ayakan_pemilah` (*ayakan*, *trommel*, *screen*, *pemilah*, *sorting*)
  - `penangkap_logam` (*magnetic separator*, *metal detector*, *pemisah logam*)
  - `mixer_pengaduk` (*mixer*, *pengaduk*, *molen*)
  - `pencetak_paving` (*paving block*, *batako*, *press paving*)
  - `panel_kontrol` (*panel mesin*, *panel kontrol*, *panel system*, *plc*, *panel listrik*)
  - `genset` (*genset*, *generator*, *kva*)
  - `platform_tangga` (*platform*, *stairway*, *tangga*, *catwalk*, *mezzanine*)
  - `mesin_kantong_plastik` (*kantong plastik*, *bag making*, *blowing film*)

---

## 2. Pengayaan Konteks Query (Wajib!)

Pada `data_yang_dicari.xlsx`, nama produk seperti `MESIN PENGERING 1` atau `PANEL SYSTEM` terlalu pendek. Dua sumber konteks wajib digabungkan:
1. **`nama_paket`** (tersedia langsung di Excel): *"Pengadaan Mesin Pengolahan Sampah menjadi Energy Terbarukan (DOKA)"* → memberi petunjuk kuat bahwa `MESIN PENGERING 1` adalah pengering skala **industri** untuk **pengolahan sampah / plastik**, bukan pengering baju.
2. **Scraping `Link produk`** (`katalog.inaproc.id`, tahap lanjutan dengan Scrapy): mengambil deskripsi resmi, spesifikasi lengkap, dan gambar produk dari halaman aslinya.

---

## 3. Strategi MVP vs Produksi

- **MVP (`mvp/profiler.py`):** *Rule-based functional profiler* berbasis kamus konsep, regex kata kunci `BARANG`/`JASA`/`SEWA`, deteksi domain/material, dan deteksi skala (`rumah_tangga` vs `industri`). Keunggulan: cepat, deterministik, nol biaya API, dan bisa langsung memisahkan kasus ekstrem (pengering baju, jasa maintenance, sewa kendaraan).
- **Produksi (LLM Structured Output):** Ganti/perkaya fungsi `profile_product()` menggunakan LLM (API murah atau Ollama lokal) dengan prompt JSON ketat:
  - Dijalankan **1× per `produk_id` unik**.
  - Hasil disimpan di kolom `products.functional_profile JSONB` di PostgreSQL.
  - Contoh kerangka prompt:
    > "Analisis produk pengadaan berikut. Kembalikan JSON valid dengan field: `jenis_transaksi`, `objek_utama`, `domain_industri`, `fungsi_utama`, `material_input`, `skala`, `kapasitas`, `daya`. Gunakan konteks paket jika tersedia. Jangan terpengaruh kategori katalog yang mungkin salah diisi penyedia."

---

## 4. Teks Kanonik untuk Tahap Retrieval

Dari `functional_profile` dibentuk dua representasi teks terpisah:
- **`function_text`:** gabungan `jenis_transaksi`, `konsep_fungsi`, `domain_industri`, `fungsi_utama`, `material_input`, dan `skala`.
- **`spec_text`:** gabungan `nama_produk` (dinormalisasi) + `clean_spec` + nilai spesifikasi hasil regex (`daya`, `kapasitas`, `tipe_model`).
