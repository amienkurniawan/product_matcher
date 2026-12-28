# Tahap 1 — Deduplikasi, Pembersihan Noise, dan Parsing Spesifikasi

Tahap ini bertujuan memastikan setiap produk hanya muncul **sekali** dalam kondisi data **paling bersih dan terbaru** sebelum masuk ke pemodelan AI.

---

## 1. Sumber Data yang Digabungkan

### A. Data Query (`data_yang_dicari.xlsx`)
- Sheet: `Data Paket Produk`
- Kolom kunci: `produk_id`, `nama_paket`, `nama_produk`, `harga_satuan`, `status`, `Link produk`, `nama_penyedia`, `nama_instansi_pembeli`.
- **Aturan deduplikasi:**
  - Jika `produk_id` muncul lebih dari sekali (contoh: `4415bb5b-...` `MESIN PENANGKAP LOGAM` memiliki 1 baris `CANCELLED_ON_NEGOTIATION` dan 1 baris `ON_PROCESS`), prioritaskan status selain `CANCELLED_*`, lalu tanggal SP terbaru.

### B. Data Kandidat (`data_yang_didapat.xlsx`)
Tiga sheet memiliki skema berbeda yang disatukan ke format kanonik:

| Sheet Asal | Kolom ID Transaksi/Snapshot | Kolom Harga Utama | Kolom Spesifikasi | Kolom Timestamp Terbaru |
| :--- | :--- | :--- | :--- | :--- |
| `Transaksi Produk Sejenis 2025` | `order_id` | `harga_satuan` | `spesifikasi_produk` | `tanggal_selesai` → `tanggal_sp` → `tanggal_input_produk` |
| `Produk Sejenis Jabar < 20250909` | `snapshot_id` | `data_riwayat_harga_setelah` → `data_riwayat_harga_sebelum` | `spesifikasi_produk_sesudah` → `spesifikasi_produk_sebelum` | `tanggal_riwayat_sesudah` → `tanggal_harga_riwayat_setelah` → `tanggal_riwayat_sebelum` → `tanggal_input_produk` |
| `TayangProduk Sejenis < 20250909` | `snapshot_id` | idem | idem | idem |

- **Aturan deduplikasi:**
  1. Kelompokkan berdasarkan `produk_id` (lintas ketiga sheet).
  2. Simpan daftar `source_sheets` sebagai informasi provenance (mis. apakah produk sudah pernah *ditransaksikan* atau baru *tayang*).
  3. Pilih 1 baris representatif dengan prioritas: timestamp terbaru → punya harga valid (`> 0`) → teks spesifikasi terpanjang.

---

## 2. Pembersihan Teks (`clean_spec`)

Di `spesifikasi_produk`, banyak teks yang tidak mendeskripsikan fungsi produk:
- **Boilerplate marketplace:** *"ketentuan pemesanan"*, *"harga belum termasuk ongkir"*, *"free packing kayu"*, *"cashback"*, *"chat admin"*, *"melayani pengiriman seluruh indonesia"*, *"pengiriman melalui marketplace dokumen saja"*.
- **Label template tanpa isi:** `Daya Listrik (Watt): -`, `Dimensi per Produk: P 0 X L 0 X T 0`, `Berat Produk: 0`, `Sertifikat ...: Tidak Memiliki`.
- **Karakter non-teks:** emoji (`✅`, `❗`, `✔`), karakter mojibake (``, `Ï†`), bullet berulang, spasi/newline berlebih.
- **Normalisasi typo umum:** `driyer` → `dryer`, `linnya` → `lainnya`, `scrapper` → `scraper`, `stell` → `steel`, `incenerator` → `incinerator`, `peletizer` → `pelletizer`, `conveyer` → `conveyor`, `kompaktor` → `compactor`.

---

## 3. Ekstraksi Spesifikasi Terstruktur (Regex)

Dari teks spesifikasi mentah diekstrak atribut numerik yang berguna untuk perbandingan kapasitas dan verifikasi:

| Field | Contoh Input | Hasil Parsing |
| :--- | :--- | :--- |
| `satuan` | `Satuan Barang: UNIT` | `UNIT` |
| `daya_watt` | `DAYA LISTRIK : 3000 Watt` / `27 kw` | `3000.0` (dinormalisasi ke Watt) |
| `daya_kva` | `GENSET 20 KVA` | `20.0` |
| `kapasitas_kg` | `Kapasitas 5000 Kg` / `5 Ton` | `5000.0` (dinormalisasi ke kg) |
| `kapasitas_liter` | `120 liter` | `120.0` |
| `berat_gr` | `Berat Produk: 65000 GR` | `65000.0` |
| `dimensi` | `P 120 CM X L 70 CM X T 110 CM` | `120x70x110 cm` |
| `tipe_model` | `Tipe: LDE65` / `Model RD 600` | `LDE65` / `RD 600` |

> **Catatan implementasi MVP:** seluruh logika tahap ini diimplementasikan di [`mvp/preprocess.py`](../mvp/preprocess.py).
