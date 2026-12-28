# Laporan Hasil MVP Product Matcher (`Sampel data/v6`)

- **Waktu eksekusi:** `81.75` detik
- **Query (`data_yang_dicari.xlsx`):** 29 baris → **28 produk unik** (duplikat dihapus: 1)
- **Kandidat (`data_yang_didapat.xlsx`):** 36959 baris → **18051 produk unik** (duplikat dihapus: 18908, hemat **51.2%**)

## Rincian Baris per Sheet Kandidat

- `Transaksi Produk Sejenis 2025`: 3135 baris
- `Produk Sejenis Jabar < 20250909`: 3037 baris
- `TayangProduk Sejenis < 20250909`: 30787 baris

## Distribusi `jenis_transaksi` Kandidat Unik (Tahap 2)

- `BARANG`: 16902
- `JASA_PEMASANGAN`: 718
- `SEWA`: 292
- `JASA_PERBAIKAN`: 83
- `JASA_LAINNYA`: 56

## Distribusi `skala` Kandidat Unik (Tahap 2)

- `industri`: 9583
- `tidak_diketahui`: 7171
- `rumah_tangga`: 1136
- `komersial`: 161

## Distribusi `match_grade` Top-10 Seluruh Query (Tahap 5)

- `COCOK_LANGSUNG`: 190
- `FUNGSI_SEJENIS`: 59
- `TIDAK_COCOK`: 22
- `KOMPONEN_TERKAIT`: 9

- **Contoh noise yang berhasil disaring (JASA/SEWA/konflik domain):** 24 sampel dicatat di sheet `Filtered Out Noise`.

## Cuplikan Top-3 untuk Produk Kunci

### MESIN PENGERING 1

| Rank | Nama Kandidat | Grade | Skor | Hargaflag | Alasan |
| :---: | :--- | :--- | :---: | :--- | :--- |
| 1 | Mesin Pengering | `COCOK_LANGSUNG` | 0.731 | `CEK_JAUH_LEBIH_RENDAH` | konsep fungsi cocok (pengering_industri); catatan harga 0.06x dari query (CEK_JAUH_LEBIH_RENDAH) |
| 2 | Mesin Pengering 8,5 Kg | `COCOK_LANGSUNG` | 0.722 | `CEK_JAUH_LEBIH_RENDAH` | konsep fungsi cocok (pengering_industri); catatan harga 0.04x dari query (CEK_JAUH_LEBIH_RENDAH) |
| 3 | MESIN PENGERING SAMPAH_DP | `COCOK_LANGSUNG` | 0.694 | `WAJAR` | konsep fungsi cocok (pengering_industri); skala selaras (industri); material relevan (sampah) |

### MESIN PENGHANCUR PLASTIK

| Rank | Nama Kandidat | Grade | Skor | Hargaflag | Alasan |
| :---: | :--- | :--- | :---: | :--- | :--- |
| 1 | Mesin Cacah Plastik Alat Penghancur Plastik | `COCOK_LANGSUNG` | 0.792 | `CEK_JAUH_LEBIH_RENDAH` | konsep fungsi cocok (penghancur_plastik); material relevan (plastik); catatan harga 0.0x dari query (CEK_JAUH_LEBIH_RENDAH) |
| 2 | Mesin Penghancur Plastik | `COCOK_LANGSUNG` | 0.779 | `CEK_JAUH_LEBIH_RENDAH` | konsep fungsi cocok (penghancur_plastik); skala selaras (industri); material relevan (plastik); catatan harga 0.04x dari query (CEK_JAUH_LEBIH_RENDAH) |
| 3 | Mesin Penghancur Sampah Plastik | `COCOK_LANGSUNG` | 0.777 | `CEK_JAUH_LEBIH_RENDAH` | konsep fungsi cocok (penghancur_plastik); skala selaras (industri); material relevan (plastik, sampah); catatan harga 0.03x dari query (CEK_JAUH_LEBIH_RENDAH) |

### PANEL MESIN

| Rank | Nama Kandidat | Grade | Skor | Hargaflag | Alasan |
| :---: | :--- | :--- | :---: | :--- | :--- |
| 1 | Panel Mesin Pengolahan Sampah | `COCOK_LANGSUNG` | 0.692 | `CEK_JAUH_LEBIH_RENDAH` | konsep fungsi cocok (panel_kontrol); skala selaras (industri); material relevan (sampah); catatan harga 0.18x dari query (CEK_JAUH_LEBIH_RENDAH) |
| 2 | Electrical Control Panel For Waste Management Control System | `COCOK_LANGSUNG` | 0.636 | `CEK_JAUH_LEBIH_TINGGI` | konsep fungsi cocok (panel_kontrol); skala selaras (industri); material relevan (sampah); catatan harga 22.14x dari query (CEK_JAUH_LEBIH_TINGGI) |
| 3 | Panel Distribusi Data Centre dan Stabilizer Beserta Grouding System | `FUNGSI_SEJENIS` | 0.598 | `WAJAR` | konsep fungsi cocok (panel_kontrol); skala selaras (industri) |

### CONVEYOR TRANSFER

| Rank | Nama Kandidat | Grade | Skor | Hargaflag | Alasan |
| :---: | :--- | :--- | :---: | :--- | :--- |
| 1 | konveyor transfer | `COCOK_LANGSUNG` | 0.823 | `WAJAR` | konsep fungsi cocok (conveyor); skala selaras (industri) |
| 2 | konveyor transfer | `COCOK_LANGSUNG` | 0.819 | `WAJAR` | konsep fungsi cocok (conveyor); skala selaras (industri) |
| 3 | CONVEYOR TRANSFER | `COCOK_LANGSUNG` | 0.782 | `WAJAR` | konsep fungsi cocok (conveyor); skala selaras (industri) |

### GENSET 20 KVA

| Rank | Nama Kandidat | Grade | Skor | Hargaflag | Alasan |
| :---: | :--- | :--- | :---: | :--- | :--- |
| 1 | GENSET 20 KVA | `COCOK_LANGSUNG` | 0.772 | `WAJAR` | konsep fungsi cocok (genset); skala selaras (industri) |
| 2 | Genset 20 KVA Open Type Deutz | `COCOK_LANGSUNG` | 0.719 | `WAJAR` | konsep fungsi cocok (genset); skala selaras (industri); material relevan (sampah) |
| 3 | Gensett 20 KVA Silent Type YANMAR. | `COCOK_LANGSUNG` | 0.695 | `WAJAR` | konsep fungsi cocok (genset); skala selaras (industri); material relevan (sampah) |
