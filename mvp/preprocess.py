"""Tahap 1: Deduplikasi, pembersihan noise teks, normalisasi typo, dan parsing spesifikasi."""

from __future__ import annotations

import re
from typing import Any

import pandas as pd

from .config import (
    BOILERPLATE_PATTERNS,
    CANDIDATE_FILE,
    CANDIDATE_SHEETS,
    QUERY_FILE,
    QUERY_SHEET,
    TYPO_MAP,
)


def safe_str(value: Any) -> str:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return ""
    text = str(value).strip()
    return "" if text.lower() in {"nan", "none", "null", "-"} else text


def _parse_single_number(raw: str) -> float | None:
    text = re.sub(r"[^\d.,]", "", raw)
    if not text:
        return None
    if "," in text and "." in text:
        text = text.replace(".", "").replace(",", ".")
    elif "," in text and len(text.split(",")[-1]) <= 2:
        text = text.replace(",", ".")
    else:
        text = text.replace(",", "")
    try:
        val = float(text)
        return val if val > 0 else None
    except ValueError:
        return None


def safe_float(value: Any) -> float | None:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return None
    if isinstance(value, (int, float)):
        val = float(value)
        return val if val > 0 else None
    s = str(value).strip()
    # Tangani format harga per wilayah Inaproc ("Nama Provinsi: ... Harga: 1665000")
    region_prices = re.findall(r"harga\s*:\s*([\d.,]+)", s, re.I)
    if region_prices:
        vals = [v for mp in region_prices if (v := _parse_single_number(mp)) is not None]
        if vals:
            vals.sort()
            return vals[len(vals) // 2]
    # Jika string masih memuat banyak baris teks tak terstruktur, jangan gabung semua digitnya
    if "\n" in s:
        m_first = re.search(r"[\d.,]{3,}", s)
        return _parse_single_number(m_first.group(0)) if m_first else None
    return _parse_single_number(s)


def parse_timestamp(value: Any) -> pd.Timestamp:
    if value is None or (isinstance(value, float) and pd.isna(value)):
        return pd.NaT
    ts = pd.to_datetime(value, errors="coerce")
    return ts if not pd.isna(ts) else pd.NaT


_TYPO_RE = re.compile(
    r"\b(" + "|".join(re.escape(k) for k in TYPO_MAP) + r")\b",
    re.IGNORECASE,
)
_BOILERPLATE_RES = [re.compile(p, re.IGNORECASE | re.DOTALL) for p in BOILERPLATE_PATTERNS]
_EMPTY_LINE_RE = re.compile(
    r"^(?:(?:dimensi per produk\s*:\s*)?p\s*0\s*x\s*l\s*0\s*x\s*t\s*0|berat produk\s*:\s*0\b|(?:deskripsi produk|spesifikasi produk|komposisi|daya listrik \(watt\)|garansi|tipe)\s*:?\s*(?:-|ya|tidak tersedia|tidak ada)?$|\d+[\.\)]\s*$)",
    re.IGNORECASE,
)


def normalize_typos(text: str) -> str:
    if not text:
        return ""
    return _TYPO_RE.sub(lambda m: TYPO_MAP[m.group(1).lower()], text.lower())


def strip_noise_chars(text: str) -> str:
    if not text:
        return ""
    # Hapus mojibake umum dan simbol dekoratif/emoji, pertahankan alfanumerik & tanda baca teknis
    text = text.replace("Ï†", "diameter ").replace("\ufffd", " ")
    text = text.replace("\t", " ")
    text = re.sub(r"[^\w\s.,:/()\-+&%°xX]", " ", text, flags=re.UNICODE)
    text = re.sub(r"[_]+", " ", text)
    text = re.sub(r"[ \t]{2,}", " ", text)
    text = re.sub(r"\n{2,}", "\n", text)
    return text.strip()


def clean_spec(raw_spec: str) -> str:
    """Bersihkan boilerplate promosi, label kosong, emoji, dan duplikasi spasi."""
    if not raw_spec:
        return ""
    text = raw_spec.replace("\r\n", "\n").replace("\r", "\n")
    text = re.sub(r"\\n", "\n", text)
    lower_clean = strip_noise_chars(text)

    for pat in _BOILERPLATE_RES:
        lower_clean = pat.sub(" ", lower_clean)

    kept_lines: list[str] = []
    seen_lines: set[str] = set()
    for line in lower_clean.split("\n"):
        line = re.sub(r"\s+", " ", line).strip(" -:,;")
        if not line or len(line) < 3:
            continue
        if _EMPTY_LINE_RE.match(line):
            continue
        norm_key = line.lower()
        if norm_key in seen_lines:
            continue
        seen_lines.add(norm_key)
        kept_lines.append(line)

    cleaned = " | ".join(kept_lines)
    cleaned = normalize_typos(cleaned)
    return re.sub(r"\s+", " ", cleaned).strip()


def parse_structured_specs(raw_text: str) -> dict[str, Any]:
    """Ekstrak spesifikasi numerik terstruktur dari gabungan nama + spesifikasi."""
    text = (raw_text or "").replace("\\n", "\n")
    low = text.lower()

    result: dict[str, Any] = {
        "satuan": None,
        "daya_watt": None,
        "daya_kva": None,
        "kapasitas_kg": None,
        "kapasitas_liter": None,
        "berat_gr": None,
        "dimensi": None,
        "tipe_model": None,
    }

    m = re.search(r"satuan barang\s*:\s*([A-Za-z0-9/ ]{1,20})", text, re.I)
    if m:
        result["satuan"] = m.group(1).strip().upper()

    m_kva = re.search(r"\b(\d+(?:[.,]\d+)?)\s*kva\b", low)
    if m_kva:
        result["daya_kva"] = safe_float(m_kva.group(1))

    m_kw = re.search(r"(?:daya(?:\s+listrik)?|motor\s+power|heater\s+power|power)\s*[:\-]?\s*(\d+(?:[.,]\d+)?)\s*kw\b", low)
    if m_kw:
        kw_val = safe_float(m_kw.group(1))
        if kw_val:
            result["daya_watt"] = round(kw_val * 1000.0, 2)
    if result["daya_watt"] is None:
        m_w = re.search(r"(?:daya(?:\s+listrik)?(?:\s*\(watt\))?)\s*[:\-]?\s*(\d+(?:[.,]\d+)?)\s*(?:watt|w)?\b", low)
        if m_w:
            w_val = safe_float(m_w.group(1))
            if w_val and w_val >= 10:
                result["daya_watt"] = w_val

    m_ton = re.search(r"kapasitas\s*[:\-]?\s*(\d+(?:[.,]\d+)?)\s*ton\b", low)
    if m_ton:
        ton_val = safe_float(m_ton.group(1))
        if ton_val:
            result["kapasitas_kg"] = round(ton_val * 1000.0, 2)
    if result["kapasitas_kg"] is None:
        m_kg = re.search(r"(?:kapasitas|capacity)\s*[:\-]?\s*(\d+(?:[.,]\d+)?)\s*kg\b", low)
        if m_kg:
            result["kapasitas_kg"] = safe_float(m_kg.group(1))

    m_ltr = re.search(r"\b(\d+(?:[.,]\d+)?)\s*(?:liter|ltr)\b", low)
    if m_ltr:
        result["kapasitas_liter"] = safe_float(m_ltr.group(1))

    m_brt = re.search(r"berat produk\s*:\s*(\d+(?:[.,]\d+)?)\s*(?:gr|gram)?", low)
    if m_brt:
        brt = safe_float(m_brt.group(1))
        if brt and brt > 0:
            result["berat_gr"] = brt

    m_dim = re.search(r"p\s*(\d+(?:[.,]\d+)?)\s*(cm|mm|m)?\s*x\s*l\s*(\d+(?:[.,]\d+)?)\s*(cm|mm|m)?\s*x\s*t\s*(\d+(?:[.,]\d+)?)\s*(cm|mm|m)?", low)
    if m_dim:
        p, u1, l, _, t, _ = m_dim.groups()
        pv, lv, tv = safe_float(p), safe_float(l), safe_float(t)
        if any(v and v > 0 for v in (pv, lv, tv)):
            unit = (u1 or "cm").lower()
            result["dimensi"] = f"{p}x{l}x{t} {unit}"

    m_tipe = re.search(r"(?:tipe|model)\s*:\s*([A-Za-z0-9\-/ ]{2,40})", text, re.I)
    if m_tipe:
        val = m_tipe.group(1).strip()
        if val.lower() not in {"ya", "-", "tidak tersedia"}:
            result["tipe_model"] = val

    return result


def load_and_clean_queries(path=QUERY_FILE, sheet_name=QUERY_SHEET) -> tuple[pd.DataFrame, dict[str, int]]:
    """Muat data_yang_dicari.xlsx dan deduplikasi per produk_id."""
    df = pd.read_excel(path, sheet_name=sheet_name)
    raw_count = len(df)

    df = df.copy()
    df["produk_id"] = df["produk_id"].map(safe_str)
    df["nama_produk"] = df["nama_produk"].map(safe_str)
    df["nama_paket"] = df["nama_paket"].map(safe_str)
    df["nama_penyedia"] = df["nama_penyedia"].map(safe_str)
    df["url_produk"] = df.get("Link produk", "").map(safe_str)
    df["harga"] = df["harga_satuan"].map(safe_float)
    df["status"] = df["status"].map(safe_str)
    df["tanggal_ref"] = pd.to_datetime(df["tanggal_sp"], errors="coerce")

    # Prioritaskan status bukan CANCELLED_* lalu tanggal terbaru
    df["_is_cancelled"] = df["status"].str.upper().str.startswith("CANCELLED")
    df = df.sort_values(
        by=["produk_id", "_is_cancelled", "tanggal_ref"],
        ascending=[True, True, False],
        na_position="last",
    )
    dedup = df.drop_duplicates(subset=["produk_id"], keep="first").reset_index(drop=True)

    dedup["nama_norm"] = dedup["nama_produk"].map(lambda x: normalize_typos(strip_noise_chars(x)))
    dedup["clean_spec"] = ""
    specs = dedup["nama_produk"].map(parse_structured_specs)
    spec_df = pd.DataFrame(specs.tolist())
    out = pd.concat([
        dedup[[
            "produk_id", "nama_paket", "nama_produk", "nama_norm",
            "nama_penyedia", "harga", "status", "url_produk", "clean_spec",
        ]],
        spec_df,
    ], axis=1)

    stats = {
        "raw_query_rows": raw_count,
        "unique_query_products": len(out),
        "dedup_query_removed": raw_count - len(out),
    }
    return out, stats


def _standardize_candidate_sheet(df: pd.DataFrame, sheet_name: str) -> pd.DataFrame:
    """Satukan kolom dari 3 sheet data_yang_didapat.xlsx ke skema kanonik."""
    is_tx = sheet_name == "Transaksi Produk Sejenis 2025"

    out = pd.DataFrame()
    out["source_sheet"] = [sheet_name] * len(df)
    out["produk_id"] = df["produk_id"].map(safe_str)
    out["nama_produk"] = df["nama_produk"].map(safe_str)
    out["nama_penyedia"] = df["nama_penyedia"].map(safe_str)
    out["kategori_lv1"] = df["kategori_lv1"].map(safe_str)
    out["kategori_lv2"] = df["kategori_lv2"].map(safe_str)
    out["kategori_lv3"] = df["kategori_lv3"].map(safe_str)
    out["url_produk"] = df["url_produk"].map(safe_str)

    if is_tx:
        out["harga"] = df["harga_satuan"].map(safe_float)
        out["raw_spec"] = df["spesifikasi_produk"].map(safe_str)
        out["nama_paket_asal"] = df["nama_paket"].map(safe_str)
        out["apakah_produk_tayang"] = ""
        ts_sel = pd.to_datetime(df["tanggal_selesai"], errors="coerce")
        ts_sp = pd.to_datetime(df["tanggal_sp"], errors="coerce")
        ts_in = pd.to_datetime(df["tanggal_input_produk"], errors="coerce")
        out["tanggal_ref"] = ts_sel.fillna(ts_sp).fillna(ts_in)
    else:
        h_after = df["data_riwayat_harga_setelah"].map(safe_float)
        h_before = df["data_riwayat_harga_sebelum"].map(safe_float)
        out["harga"] = h_after.fillna(h_before)

        s_after = df["spesifikasi_produk_sesudah"].map(safe_str)
        s_before = df["spesifikasi_produk_sebelum"].map(safe_str)
        out["raw_spec"] = s_after.where(s_after.str.len() > 0, s_before)
        out["nama_paket_asal"] = ""
        out["apakah_produk_tayang"] = df["apakah_produk_tayang"].map(safe_str)

        t1 = pd.to_datetime(df["tanggal_riwayat_sesudah"], errors="coerce")
        t2 = pd.to_datetime(df["tanggal_harga_riwayat_setelah"], errors="coerce")
        t3 = pd.to_datetime(df["tanggal_riwayat_sebelum"], errors="coerce")
        t4 = pd.to_datetime(df["tanggal_input_produk"], errors="coerce")
        out["tanggal_ref"] = t1.fillna(t2).fillna(t3).fillna(t4)

    return out


def load_and_clean_candidates(
    path=CANDIDATE_FILE,
    sheet_names=CANDIDATE_SHEETS,
) -> tuple[pd.DataFrame, dict[str, Any]]:
    """Muat ketiga sheet data_yang_didapat.xlsx, gabung, deduplikasi per produk_id, bersihkan teks."""
    frames: list[pd.DataFrame] = []
    per_sheet_counts: dict[str, int] = {}

    # Parse sekali dengan ExcelFile agar file 12 MB tidak dibuka 3 kali
    with pd.ExcelFile(path, engine="openpyxl") as xl:
        for sname in sheet_names:
            raw_df = xl.parse(sname)
            per_sheet_counts[sname] = len(raw_df)
            frames.append(_standardize_candidate_sheet(raw_df, sname))

    combined = pd.concat(frames, ignore_index=True)
    raw_total = len(combined)
    combined = combined[combined["produk_id"].str.len() > 0].copy()

    # Simpan provenance sheet per produk_id
    provenance = (
        combined.groupby("produk_id")["source_sheet"]
        .apply(lambda s: " | ".join(sorted(set(s))))
        .rename("source_sheets")
    )
    has_tx = (
        combined.assign(_is_tx=combined["source_sheet"].eq("Transaksi Produk Sejenis 2025"))
        .groupby("produk_id")["_is_tx"]
        .any()
        .rename("pernah_transaksi")
    )

    combined["_has_price"] = combined["harga"].notna() & (combined["harga"] > 0)
    combined["_spec_len"] = combined["raw_spec"].str.len()

    # Urutkan agar baris terbaik per produk_id di atas:
    # timestamp terbaru -> punya harga -> spesifikasi terpanjang
    combined = combined.sort_values(
        by=["produk_id", "tanggal_ref", "_has_price", "_spec_len"],
        ascending=[True, False, False, False],
        na_position="last",
    )
    dedup = combined.drop_duplicates(subset=["produk_id"], keep="first").reset_index(drop=True)
    dedup = dedup.merge(provenance, on="produk_id", how="left")
    dedup = dedup.merge(has_tx, on="produk_id", how="left")

    dedup["nama_norm"] = dedup["nama_produk"].map(lambda x: normalize_typos(strip_noise_chars(x)))
    dedup["clean_spec"] = dedup["raw_spec"].map(clean_spec)
    parsed_specs = [
        parse_structured_specs(f"{nama}\n{spec}")
        for nama, spec in zip(dedup["nama_produk"], dedup["raw_spec"])
    ]
    spec_df = pd.DataFrame(parsed_specs)

    out = pd.concat([
        dedup[[
            "produk_id", "nama_produk", "nama_norm", "nama_penyedia",
            "kategori_lv1", "kategori_lv2", "kategori_lv3",
            "harga", "apakah_produk_tayang", "url_produk",
            "source_sheets", "pernah_transaksi", "nama_paket_asal", "clean_spec",
        ]],
        spec_df,
    ], axis=1)

    stats = {
        "per_sheet_rows": per_sheet_counts,
        "raw_candidate_rows": raw_total,
        "unique_candidate_products": len(out),
        "dedup_candidate_removed": raw_total - len(out),
        "dedup_reduction_pct": round((1 - len(out) / max(raw_total, 1)) * 100, 1),
    }
    return out, stats
