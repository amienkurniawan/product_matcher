"""Tahap 3-5 (MVP): Hybrid retrieval (NumPy TF-IDF + BM25 + concept overlap),
hard filter jenis_transaksi, soft penalty skala/domain, price sanity flag, dan grading.
"""

from __future__ import annotations

import math
import re
from collections import Counter, defaultdict
from typing import Any

import numpy as np
import pandas as pd

from .config import (
    CONFLICTING_CONCEPTS,
    FINAL_TOP_K,
    GRADE_DIRECT_MIN,
    GRADE_RELATED_MIN,
    GRADE_SIMILAR_MIN,
    RETRIEVAL_TOP_K,
    STOPWORDS,
    WEIGHT_BM25,
    WEIGHT_FUNCTION,
    WEIGHT_SPEC,
)


_TOKEN_RE = re.compile(r"[a-z0-9]+")


def tokenize(text: str, use_bigrams: bool = False) -> list[str]:
    raw = [t for t in _TOKEN_RE.findall((text or "").lower()) if len(t) >= 2 and t not in STOPWORDS]
    if not use_bigrams or len(raw) < 2:
        return raw
    bigrams = [f"{raw[i]}_{raw[i + 1]}" for i in range(len(raw) - 1)]
    return raw + bigrams


def char_ngrams(text: str, n_min: int = 3, n_max: int = 4) -> list[str]:
    """Ekstrak char n-gram pada teks pendek untuk toleransi typo & kode model."""
    compact = re.sub(r"[^a-z0-9 ]+", " ", (text or "").lower())
    compact = re.sub(r"\s+", " ", compact).strip()[:160]
    grams: list[str] = []
    for token in compact.split(" "):
        if len(token) < n_min:
            continue
        padded = f"<{token}>"
        for n in range(n_min, n_max + 1):
            for i in range(len(padded) - n + 1):
                grams.append(padded[i : i + n])
    return grams


class SparseHybridIndex:
    """Inverted-index TF-IDF + BM25 murni Python/NumPy (cepat & tanpa dependensi ML berat)."""

    def __init__(self, doc_texts: list[str], use_bigrams: bool = True, use_chars: bool = False):
        self.n_docs = len(doc_texts)
        self.use_bigrams = use_bigrams
        self.use_chars = use_chars
        self.postings: dict[str, list[tuple[int, float]]] = defaultdict(list)
        self.idf: dict[str, float] = {}
        self.doc_norms = np.zeros(self.n_docs, dtype=np.float32)
        self.doc_lens = np.zeros(self.n_docs, dtype=np.float32)
        self.bm25_postings: dict[str, list[tuple[int, int]]] = defaultdict(list)
        self.avgdl = 1.0
        self._build(doc_texts)

    def _extract(self, text: str) -> list[str]:
        tokens = tokenize(text, use_bigrams=self.use_bigrams)
        if self.use_chars:
            tokens.extend(f"c:{g}" for g in char_ngrams(text))
        return tokens

    def _build(self, doc_texts: list[str]) -> None:
        df_counts: Counter[str] = Counter()
        doc_tfs: list[Counter[str]] = []

        for idx, text in enumerate(doc_texts):
            toks = self._extract(text)
            self.doc_lens[idx] = max(len(toks), 1)
            tf = Counter(toks)
            doc_tfs.append(tf)
            for term in tf:
                df_counts[term] += 1

        self.avgdl = float(self.doc_lens.mean()) if self.n_docs > 0 else 1.0

        for term, df in df_counts.items():
            # Smoothed IDF
            self.idf[term] = math.log((self.n_docs + 1.0) / (df + 1.0)) + 1.0

        for idx, tf in enumerate(doc_tfs):
            sq_sum = 0.0
            for term, count in tf.items():
                w = (1.0 + math.log(count)) * self.idf[term]
                self.postings[term].append((idx, w))
                if not term.startswith("c:"):
                    self.bm25_postings[term].append((idx, count))
                sq_sum += w * w
            self.doc_norms[idx] = math.sqrt(sq_sum) if sq_sum > 0 else 1.0

    def cosine_scores(self, query_text: str) -> np.ndarray:
        scores = np.zeros(self.n_docs, dtype=np.float32)
        q_tf = Counter(self._extract(query_text))
        if not q_tf:
            return scores
        q_sq = 0.0
        q_weights: dict[str, float] = {}
        for term, count in q_tf.items():
            idf = self.idf.get(term)
            if idf is None:
                continue
            w = (1.0 + math.log(count)) * idf
            q_weights[term] = w
            q_sq += w * w
        if q_sq == 0.0:
            return scores
        q_norm = math.sqrt(q_sq)

        for term, qw in q_weights.items():
            for doc_idx, dw in self.postings[term]:
                scores[doc_idx] += qw * dw

        scores /= (self.doc_norms * q_norm + 1e-8)
        return scores

    def bm25_scores(self, query_text: str, k1: float = 1.5, b: float = 0.75) -> np.ndarray:
        scores = np.zeros(self.n_docs, dtype=np.float32)
        q_terms = set(tokenize(query_text, use_bigrams=False))
        if not q_terms:
            return scores
        for term in q_terms:
            posting = self.bm25_postings.get(term)
            if not posting:
                continue
            df = len(posting)
            idf = math.log((self.n_docs - df + 0.5) / (df + 0.5) + 1.0)
            for doc_idx, tf in posting:
                dl = self.doc_lens[doc_idx]
                denom = tf + k1 * (1.0 - b + b * dl / self.avgdl)
                scores[doc_idx] += idf * (tf * (k1 + 1.0) / denom)
        max_s = float(scores.max())
        if max_s > 0:
            scores /= max_s
        return scores


def compute_price_flag(q_price: float | None, c_price: float | None) -> tuple[str, float | None]:
    if q_price is None or c_price is None or q_price <= 0 or c_price <= 0:
        return "HARGA_KOSONG", None
    ratio = round(c_price / q_price, 2)
    if ratio < 0.25:
        return "CEK_JAUH_LEBIH_RENDAH", ratio
    if ratio > 3.0:
        return "CEK_JAUH_LEBIH_TINGGI", ratio
    return "WAJAR", ratio


def concept_overlap_score(q_concepts: list[str], c_concepts: list[str]) -> tuple[float, bool]:
    if not q_concepts:
        return 0.0, False
    qs, cs = set(q_concepts), set(c_concepts)
    # Cek konflik domain eksplisit (mis. pengering_industri vs pengering_pakaian)
    has_conflict = any(bool(CONFLICTING_CONCEPTS.get(qc, set()) & cs) for qc in qs)
    if has_conflict and not (qs & cs):
        return 0.0, True
    inter = qs & cs
    if not inter:
        return 0.0, False
    # Kombinasi recall terhadap query dan Jaccard agar lebih adil untuk produk multifungsi
    recall = len(inter) / len(qs)
    jaccard = len(inter) / len(qs | cs)
    return 0.65 * recall + 0.35 * jaccard, False


def grade_and_reason(
    q_profile: dict[str, Any],
    c_profile: dict[str, Any],
    final_score: float,
    concept_score: float,
    has_conflict: bool,
    price_flag: str,
    price_ratio: float | None,
    c_nama: str,
) -> tuple[str, str]:
    reasons: list[str] = []
    q_jenis = q_profile["jenis_transaksi"]
    c_jenis = c_profile["jenis_transaksi"]

    if q_jenis == "BARANG" and c_jenis != "BARANG":
        return "TIDAK_COCOK", f"Disaring: kandidat terdeteksi sebagai {c_jenis}, bukan pembelian BARANG."

    if has_conflict:
        return (
            "TIDAK_COCOK",
            f"Konflik fungsi/peruntukan: query={q_profile['domain_industri']} vs kandidat={c_profile['domain_industri']}.",
        )

    q_concepts = set(q_profile["konsep_fungsi"])
    c_concepts = set(c_profile["konsep_fungsi"])
    shared = sorted(q_concepts & c_concepts)

    if shared:
        reasons.append(f"konsep fungsi cocok ({', '.join(shared)})")
    else:
        reasons.append("kecocokan berbasis kemiripan teks/spesifikasi")

    if q_profile["skala"] == "industri" and c_profile["skala"] == "rumah_tangga":
        reasons.append("peringatan: skala kandidat rumah tangga vs query industri")
    elif q_profile["skala"] == c_profile["skala"] and q_profile["skala"] != "tidak_diketahui":
        reasons.append(f"skala selaras ({q_profile['skala']})")

    q_mat = set(q_profile["material_input"])
    c_mat = set(c_profile["material_input"])
    shared_mat = sorted(q_mat & c_mat)
    if shared_mat:
        reasons.append(f"material relevan ({', '.join(shared_mat)})")

    if price_flag in {"CEK_JAUH_LEBIH_RENDAH", "CEK_JAUH_LEBIH_TINGGI"} and price_ratio is not None:
        reasons.append(f"catatan harga {price_ratio}x dari query ({price_flag})")

    if shared and final_score >= GRADE_DIRECT_MIN and not (
        q_profile["skala"] == "industri" and c_profile["skala"] == "rumah_tangga"
    ):
        grade = "COCOK_LANGSUNG"
    elif (shared and final_score >= GRADE_SIMILAR_MIN) or final_score >= GRADE_DIRECT_MIN:
        grade = "FUNGSI_SEJENIS"
    elif final_score >= GRADE_RELATED_MIN or concept_score > 0:
        grade = "KOMPONEN_TERKAIT"
    else:
        grade = "TIDAK_COCOK"

    return grade, "; ".join(reasons)


def run_hybrid_matching(
    queries_df: pd.DataFrame,
    candidates_df: pd.DataFrame,
    query_profiles: list[dict[str, Any]],
    cand_profiles: list[dict[str, Any]],
    retrieval_top_k: int = RETRIEVAL_TOP_K,
    final_top_k: int = FINAL_TOP_K,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Jalankan Tahap 3–5 MVP untuk seluruh query terhadap seluruh kandidat unik."""
    func_texts = [p["function_text"] for p in cand_profiles]
    spec_texts = [p["spec_text"] for p in cand_profiles]

    func_index = SparseHybridIndex(func_texts, use_bigrams=True, use_chars=False)
    spec_index = SparseHybridIndex(spec_texts, use_bigrams=True, use_chars=True)

    cand_jenis = [p["jenis_transaksi"] for p in cand_profiles]
    cand_skala = [p["skala"] for p in cand_profiles]
    cand_concepts = [p["konsep_fungsi"] for p in cand_profiles]
    cand_domain = [p["domain_industri"] for p in cand_profiles]

    matches_rows: list[dict[str, Any]] = []
    filtered_rows: list[dict[str, Any]] = []

    for qi in range(len(queries_df)):
        q_row = queries_df.iloc[qi]
        qp = query_profiles[qi]
        q_price = q_row["harga"] if pd.notna(q_row["harga"]) else None

        f_sim = func_index.cosine_scores(qp["function_text"])
        s_sim = spec_index.cosine_scores(qp["spec_text"])
        bm25 = spec_index.bm25_scores(q_row["nama_norm"])

        # Skor retrieval awal (Tahap 3)
        raw_combo = WEIGHT_FUNCTION * f_sim + WEIGHT_SPEC * s_sim + WEIGHT_BM25 * bm25

        # Ambil kandidat teratas yang lebih lebar untuk menangkap juga noise yang akan disaring
        pool_size = min(max(retrieval_top_k * 2, 100), len(candidates_df))
        top_idx = np.argpartition(raw_combo, -pool_size)[-pool_size:]
        top_idx = top_idx[np.argsort(raw_combo[top_idx])[::-1]]

        scored_valid: list[dict[str, Any]] = []
        for ci in top_idx:
            c_row = candidates_df.iloc[int(ci)]
            cp = cand_profiles[int(ci)]
            c_price = c_row["harga"] if pd.notna(c_row["harga"]) else None

            c_ov, has_conflict = concept_overlap_score(qp["konsep_fungsi"], cp["konsep_fungsi"])
            # Gabungkan kemiripan fungsi teks + konsep kanonik
            function_score = min(1.0, 0.45 * float(f_sim[ci]) + 0.55 * c_ov) if qp["konsep_fungsi"] else float(f_sim[ci])
            spec_score = float(s_sim[ci])
            bm25_score = float(bm25[ci])

            base_score = (
                WEIGHT_FUNCTION * function_score
                + WEIGHT_SPEC * spec_score
                + WEIGHT_BM25 * bm25_score
            )

            # Tahap 4A: Hard filter jenis_transaksi
            if qp["jenis_transaksi"] == "BARANG" and cp["jenis_transaksi"] != "BARANG":
                if len([r for r in filtered_rows if r["query_produk_id"] == q_row["produk_id"]]) < 10:
                    filtered_rows.append({
                        "query_produk_id": q_row["produk_id"],
                        "query_nama_produk": q_row["nama_produk"],
                        "candidate_produk_id": c_row["produk_id"],
                        "candidate_nama_produk": c_row["nama_produk"],
                        "candidate_kategori": f"{c_row['kategori_lv1']} > {c_row['kategori_lv3']}",
                        "alasan_disaring": f"jenis_transaksi={cp['jenis_transaksi']} (query=BARANG)",
                        "raw_retrieval_score": round(float(raw_combo[ci]), 4),
                        "candidate_harga": c_price,
                        "url_produk": c_row["url_produk"],
                    })
                continue

            # Tahap 4B: Soft penalty skala & konflik domain
            penalty = 0.0
            if has_conflict:
                penalty += 0.35
                if len([r for r in filtered_rows if r["query_produk_id"] == q_row["produk_id"]]) < 10:
                    filtered_rows.append({
                        "query_produk_id": q_row["produk_id"],
                        "query_nama_produk": q_row["nama_produk"],
                        "candidate_produk_id": c_row["produk_id"],
                        "candidate_nama_produk": c_row["nama_produk"],
                        "candidate_kategori": f"{c_row['kategori_lv1']} > {c_row['kategori_lv3']}",
                        "alasan_disaring": f"konflik_domain ({cp['domain_industri']} vs {qp['domain_industri']})",
                        "raw_retrieval_score": round(float(raw_combo[ci]), 4),
                        "candidate_harga": c_price,
                        "url_produk": c_row["url_produk"],
                    })
                continue

            if qp["skala"] == "industri" and cp["skala"] == "rumah_tangga":
                penalty += 0.25
            if qp["konsep_fungsi"] and not cp["konsep_fungsi"]:
                penalty += 0.08
            elif qp["konsep_fungsi"] and c_ov == 0.0:
                penalty += 0.12

            final_score = max(0.0, min(1.0, base_score - penalty))

            # Tahap 4C: Price sanity flag (hanya peringatan, tidak membuang)
            price_flag, price_ratio = compute_price_flag(q_price, c_price)

            # Tahap 5: Grading & alasan kecocokan
            grade, reason = grade_and_reason(
                qp, cp, final_score, c_ov, has_conflict, price_flag, price_ratio, c_row["nama_produk"]
            )

            scored_valid.append({
                "query_produk_id": q_row["produk_id"],
                "query_nama_produk": q_row["nama_produk"],
                "query_konsep": ", ".join(qp["konsep_fungsi"]),
                "query_harga": q_price,
                "candidate_produk_id": c_row["produk_id"],
                "candidate_nama_produk": c_row["nama_produk"],
                "candidate_penyedia": c_row["nama_penyedia"],
                "candidate_konsep": ", ".join(cp["konsep_fungsi"]),
                "candidate_domain": cp["domain_industri"],
                "candidate_jenis": cp["jenis_transaksi"],
                "candidate_skala": cp["skala"],
                "candidate_kategori": f"{c_row['kategori_lv1']} > {c_row['kategori_lv3']}",
                "source_sheets": c_row["source_sheets"],
                "pernah_transaksi": bool(c_row["pernah_transaksi"]),
                "candidate_harga": c_price,
                "price_ratio": price_ratio,
                "price_flag": price_flag,
                "final_score": round(final_score, 4),
                "function_score": round(function_score, 4),
                "spec_score": round(spec_score, 4),
                "bm25_score": round(bm25_score, 4),
                "penalty": round(penalty, 4),
                "match_grade": grade,
                "match_reason": reason,
                "url_produk": c_row["url_produk"],
            })

        scored_valid.sort(key=lambda r: (r["final_score"], r["function_score"]), reverse=True)
        for rank, item in enumerate(scored_valid[:final_top_k], start=1):
            item["rank"] = rank
            matches_rows.append(item)

    matches_df = pd.DataFrame(matches_rows)
    filtered_df = pd.DataFrame(filtered_rows)
    return matches_df, filtered_df
