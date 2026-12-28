"""Tahap 2: Functional Profiler (MVP rule-based, mengikuti skema JSON target LLM)."""

from __future__ import annotations

import re
from typing import Any

from .config import CONCEPT_PATTERNS, MATERIAL_PATTERNS


_COMPILED_CONCEPTS = {
    k: re.compile("|".join(f"(?:{p})" for p in pats), re.I)
    for k, pats in CONCEPT_PATTERNS.items()
}
_COMPILED_MATERIALS = {
    k: re.compile("|".join(f"(?:{p})" for p in pats), re.I)
    for k, pats in MATERIAL_PATTERNS.items()
}
_SEWA_RE = re.compile(r"^(?:jasa\s+)?(?:sewa|rental|penyewaan)\b|\bsewa\s+(?:kendaraan|mobil|bus|truck|alat|mesin|tempat|gedung)\b", re.I)
_PERBAIKAN_RE = re.compile(r"^jasa\s+(?:maintenance|perbaikan|servis|service|reparasi|overhaul|kalibrasi)\b|\b(?:maintenance|perbaikan)\s*\(?\s*(?:perbaikan|mesin|panel|unit)\b", re.I)
_PEMASANGAN_RE = re.compile(r"^(?:jasa\s+)?(?:pemasangan|instalasi|pekerjaan\s+pemasangan|assembly|commissioning)\b", re.I)
_JASA_LAIN_RE = re.compile(r"^jasa\b|\b(?:biaya\s+jasa|sosialisasi|pelatihan|konsultansi|pengawasan|perencanaan|pengiriman)\b", re.I)
_JASA_PENGADAAN_RE = re.compile(r"^(?:pengadaan\s+jasa|belanja\s+jasa)\b", re.I)
_STRONG_IND_RE = re.compile(r"\b(?:rotary\s+dryer|plastik|sampah|limbah|pakan|gabah|padi|jagung|kopi|cat|pernis|kulit|batu\s*bata|ton|5000\s*kg|ruangan)\b", re.I)
_SCALE_HOME_RE = re.compile(r"\b(?:rumah\s+tangga|baju|pakaian|hijab|sepatu|home\s+use|portable|mini)\b", re.I)
_SCALE_KOM_OVERRIDE_RE = re.compile(r"\b(?:kapasitas\s+\d+\s*ton|industri|pabrik|komersial|hotel|rs\b|rumah\s+sakit)\b", re.I)
_SCALE_IND_RE = re.compile(r"\b(?:industri|pabrik|ton|pengolahan\s+sampah|daur\s+ulang|pirolisis|incinerator|kva|380\s*v|3\s*phase|heavy\s+duty|proyek)\b", re.I)
_SCALE_KOM_RE = re.compile(r"\b(?:laundry|kafe|restoran|umkm|toko|kantor)\b", re.I)


def detect_transaction_type(nama_norm: str, clean_spec: str = "", kategori: str = "") -> str:
    """Klasifikasi BARANG vs JASA_PERBAIKAN / JASA_PEMASANGAN / SEWA / JASA_LAINNYA.

    Fokus pada nama_produk agar kalimat 'sudah termasuk jasa pemasangan' di deskripsi
    tidak salah mengklasifikasikan pembelian unit mesin sebagai jasa.
    """
    n = (nama_norm or "").lower().strip()
    kat = (kategori or "").lower()

    if _SEWA_RE.search(n):
        return "SEWA"
    if _PERBAIKAN_RE.search(n):
        return "JASA_PERBAIKAN"
    if _PEMASANGAN_RE.search(n):
        return "JASA_PEMASANGAN"
    if _JASA_LAIN_RE.search(n):
        return "JASA_LAINNYA"
    if "sewa kendaraan" in kat or "jasa sewa" in kat:
        return "SEWA"
    if "jasa perbaikan" in kat or "jasa pemeliharaan" in kat:
        return "JASA_PERBAIKAN"
    if _JASA_PENGADAAN_RE.search(n):
        return "JASA_LAINNYA"
    return "BARANG"


def detect_concepts(text: str) -> list[str]:
    low = (text or "").lower()
    found = [concept for concept, pat in _COMPILED_CONCEPTS.items() if pat.search(low)]

    # Jika pengering_pakaian terdeteksi bersama pengering_industri hanya karena frasa generik
    # "mesin pengering", prioritaskan pengering_pakaian kecuali ada bukti kuat industri plastik/sampah.
    if "pengering_pakaian" in found and "pengering_industri" in found:
        if not _STRONG_IND_RE.search(low):
            found.remove("pengering_industri")

    return found


def detect_materials(text: str) -> list[str]:
    low = (text or "").lower()
    return [mat for mat, pat in _COMPILED_MATERIALS.items() if pat.search(low)]


def detect_scale(
    text: str,
    concepts: list[str],
    harga: float | None = None,
    kapasitas_kg: float | None = None,
) -> str:
    low = (text or "").lower()
    if "pengering_pakaian" in concepts or _SCALE_HOME_RE.search(low):
        if _SCALE_KOM_OVERRIDE_RE.search(low):
            return "komersial"
        return "rumah_tangga"
    if _SCALE_IND_RE.search(low):
        return "industri"
    if kapasitas_kg and kapasitas_kg >= 100:
        return "industri"
    if harga and harga >= 40_000_000:
        return "industri"
    if _SCALE_KOM_RE.search(low):
        return "komersial"
    return "tidak_diketahui"


def infer_domain(concepts: list[str], materials: list[str], paket_context: str = "") -> str:
    ctx_low = (paket_context or "").lower()
    if "sampah" in ctx_low or "energy terbarukan" in ctx_low or "energi terbarukan" in ctx_low:
        return "pengolahan sampah / daur ulang plastik"
    if "pakaian_laundry" in materials or "pengering_pakaian" in concepts:
        return "laundry / pengering pakaian"
    if "ac_hvac" in materials:
        return "hvac / kelistrikan ac"
    if "cat_kulit" in materials:
        return "pengeringan cat / kayu / kulit"
    if "pakan_pertanian" in materials:
        return "pertanian / perkebunan / pakan"
    if "plastik" in materials or "sampah" in materials or any(
        c in concepts for c in ("penghancur_plastik", "pemotong_plastik", "pencuci_plastik", "peleleh_ekstruder", "pirolisis", "incinerator", "mesin_kantong_plastik")
    ):
        return "pengolahan sampah / daur ulang plastik"
    if "beton_paving" in materials or "pencetak_paving" in concepts:
        return "konstruksi / cetak paving & beton"
    if "genset" in concepts:
        return "kelistrikan / pembangkit daya"
    if "panel_kontrol" in concepts:
        return "panel kontrol / otomasi listrik"
    if "conveyor" in concepts or "hopper" in concepts or "ayakan_pemilah" in concepts or "penangkap_logam" in concepts:
        return "material handling / pemilahan industri"
    if "platform_tangga" in concepts:
        return "struktur pendukung industri"
    if "mixer_pengaduk" in concepts:
        return "pencampuran / pengadukan material"
    return "umum / belum spesifik"


def describe_function(concepts: list[str], domain: str, nama_norm: str) -> str:
    descriptions = {
        "penghancur_plastik": "mencacah atau menghancurkan limbah plastik atau botol menjadi serpihan kecil",
        "pemotong_plastik": "memotong material plastik atau botol sesuai ukuran proses lanjutan",
        "pencuci_plastik": "mencuci dan membersihkan cacahan plastik dari kotoran dan residu",
        "pengering_industri": "mengeringkan atau mengurangi kadar air material industri",
        "pengering_pakaian": "mengeringkan pakaian atau linen skala rumah tangga/laundry",
        "peleleh_ekstruder": "melelehkan dan mencetak plastik menjadi biji/pelet plastik",
        "pirolisis": "mengolah limbah plastik secara termal menjadi bahan bakar atau minyak",
        "incinerator": "membakar limbah/sampah secara terkendali dilengkapi pencucian asap",
        "conveyor": "memindahkan material antar unit mesin secara kontinu",
        "hopper": "menampung dan mengalirkan umpan material masuk ke mesin",
        "ayakan_pemilah": "mengayak dan memilah material berdasarkan ukuran",
        "penangkap_logam": "memisahkan atau mendeteksi kontaminan logam dari aliran material",
        "mixer_pengaduk": "mengaduk atau mencampur material secara merata",
        "pencetak_paving": "mencetak adonan/campuran menjadi paving block atau batako",
        "panel_kontrol": "mengendalikan, mendistribusikan, dan mengamankan daya listrik mesin",
        "genset": "membangkitkan tenaga listrik cadangan atau operasional",
        "platform_tangga": "struktur pijakan dan tangga akses operasional mesin industri",
        "mesin_kantong_plastik": "memproduksi atau mengolah kantong plastik",
    }
    if concepts:
        parts = [descriptions[c] for c in concepts if c in descriptions]
        if parts:
            return f"{'; '.join(parts)} ({domain})"
    return f"{nama_norm} ({domain})"


def profile_product(
    nama_norm: str,
    clean_spec: str = "",
    paket_context: str = "",
    kategori: str = "",
    harga: float | None = None,
    kapasitas_kg: float | None = None,
    daya_watt: float | None = None,
    daya_kva: float | None = None,
    is_query: bool = False,
) -> dict[str, Any]:
    """Bangun profil fungsi JSON terstandar untuk query maupun kandidat."""
    jenis = detect_transaction_type(nama_norm, clean_spec, kategori)

    # Konteks teks untuk konsep fungsi: fokus pada nama (+ spec singkat).
    # Untuk query, nama_paket dipakai memperkaya domain & skala, bukan mencemari objek_utama.
    primary_text = f"{nama_norm} {clean_spec[:400]}".strip()
    concepts = detect_concepts(primary_text)
    # Jika konsep masih kosong, cek nama saja tanpa potongan spec (fallback aman)
    if not concepts:
        concepts = detect_concepts(nama_norm)

    mat_source = f"{primary_text} {paket_context}" if is_query else primary_text
    materials = detect_materials(mat_source)

    scale_source = f"{primary_text} {paket_context}" if is_query else primary_text
    skala = detect_scale(scale_source, concepts, harga=harga, kapasitas_kg=kapasitas_kg)
    domain = infer_domain(concepts, materials, paket_context if is_query else "")
    fungsi = describe_function(concepts, domain, nama_norm)

    objek_utama = concepts[0].replace("_", " ") if concepts else nama_norm[:60]

    profile = {
        "jenis_transaksi": jenis,
        "objek_utama": objek_utama,
        "konsep_fungsi": concepts,
        "domain_industri": domain,
        "fungsi_utama": fungsi,
        "material_input": materials,
        "skala": skala,
        "kapasitas": f"{kapasitas_kg:g} kg" if kapasitas_kg else None,
        "daya": f"{daya_kva:g} kVA" if daya_kva else (f"{daya_watt:g} W" if daya_watt else None),
    }

    # Teks kanonik untuk tahap retrieval
    concept_words = " ".join(c.replace("_", " ") for c in concepts)
    mat_words = " ".join(m.replace("_", " ") for m in materials)
    function_text = " ".join(
        p for p in [jenis, concept_words, domain, fungsi, mat_words, skala, nama_norm] if p
    ).strip()

    spec_extras = " ".join(
        p for p in [
            f"{kapasitas_kg:g}kg" if kapasitas_kg else "",
            f"{daya_kva:g}kva" if daya_kva else "",
            f"{daya_watt:g}w" if daya_watt else "",
        ] if p
    )
    spec_text = " ".join(p for p in [nama_norm, clean_spec[:600], spec_extras] if p).strip()

    profile["function_text"] = function_text
    profile["spec_text"] = spec_text
    return profile
