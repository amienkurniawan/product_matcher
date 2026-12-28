"""Entry point CLI untuk menjalankan pipeline MVP pada Sampel data/v6."""

from __future__ import annotations

import json
import time
from pathlib import Path

import pandas as pd

from .config import OUTPUT_DIR
from .matcher import run_hybrid_matching
from .preprocess import load_and_clean_candidates, load_and_clean_queries
from .profiler import profile_product


def build_report_markdown(
    q_stats: dict,
    c_stats: dict,
    queries_df: pd.DataFrame,
    cand_df: pd.DataFrame,
    matches_df: pd.DataFrame,
    filtered_df: pd.DataFrame,
    elapsed_sec: float,
) -> str:
    grade_counts = matches_df["match_grade"].value_counts().to_dict() if len(matches_df) else {}
    jenis_counts = cand_df["jenis_transaksi"].value_counts().to_dict()
    skala_counts = cand_df["skala"].value_counts().to_dict()

    lines = [
        "# Laporan Hasil MVP Product Matcher (`Sampel data/v6`)",
        "",
        f"- **Waktu eksekusi:** `{elapsed_sec:.2f}` detik",
        f"- **Query (`data_yang_dicari.xlsx`):** {q_stats['raw_query_rows']} baris → **{q_stats['unique_query_products']} produk unik** (duplikat dihapus: {q_stats['dedup_query_removed']})",
        f"- **Kandidat (`data_yang_didapat.xlsx`):** {c_stats['raw_candidate_rows']} baris → **{c_stats['unique_candidate_products']} produk unik** (duplikat dihapus: {c_stats['dedup_candidate_removed']}, hemat **{c_stats['dedup_reduction_pct']}%**)",
        "",
        "## Rincian Baris per Sheet Kandidat",
        "",
    ]
    for sname, cnt in c_stats["per_sheet_rows"].items():
        lines.append(f"- `{sname}`: {cnt} baris")

    lines += [
        "",
        "## Distribusi `jenis_transaksi` Kandidat Unik (Tahap 2)",
        "",
    ]
    for k, v in jenis_counts.items():
        lines.append(f"- `{k}`: {v}")

    lines += [
        "",
        "## Distribusi `skala` Kandidat Unik (Tahap 2)",
        "",
    ]
    for k, v in skala_counts.items():
        lines.append(f"- `{k}`: {v}")

    lines += [
        "",
        "## Distribusi `match_grade` Top-10 Seluruh Query (Tahap 5)",
        "",
    ]
    for k, v in grade_counts.items():
        lines.append(f"- `{k}`: {v}")

    lines += [
        "",
        f"- **Contoh noise yang berhasil disaring (JASA/SEWA/konflik domain):** {len(filtered_df)} sampel dicatat di sheet `Filtered Out Noise`.",
        "",
        "## Cuplikan Top-3 untuk Produk Kunci",
        "",
    ]

    key_queries = [
        "MESIN PENGERING 1",
        "MESIN PENGHANCUR PLASTIK",
        "PANEL MESIN",
        "CONVEYOR TRANSFER",
        "GENSET 20 KVA",
    ]
    for name in key_queries:
        sub = matches_df[matches_df["query_nama_produk"] == name].head(3)
        if sub.empty:
            continue
        lines.append(f"### {name}")
        lines.append("")
        lines.append("| Rank | Nama Kandidat | Grade | Skor | Price Flag | Alasan |")
        lines.append("| :---: | :--- | :--- | :---: | :--- | :--- |")
        for _, r in sub.iterrows():
            lines.append(
                f"| {int(r['rank'])} | {r['candidate_nama_produk']} | `{r['match_grade']}` | "
                f"{r['final_score']:.3f} | `{r['price_flag']}` | {r['match_reason']} |"
            )
        lines.append("")

    return "\n".join(lines)


def main(output_dir: Path = OUTPUT_DIR) -> None:
    t0 = time.perf_counter()
    output_dir.mkdir(parents=True, exist_ok=True)

    print("[1/4] Memuat, membersihkan, dan mendeduplikasi file Excel sampel...")
    queries_df, q_stats = load_and_clean_queries()
    candidates_df, c_stats = load_and_clean_candidates()
    print(f"      Query: {q_stats['raw_query_rows']} -> {q_stats['unique_query_products']} unik")
    print(f"      Kandidat: {c_stats['raw_candidate_rows']} -> {c_stats['unique_candidate_products']} unik (-{c_stats['dedup_reduction_pct']}%)")

    print("[2/4] Menjalankan Functional Profiling (Tahap 2 — rule-based MVP)...")
    q_profiles = [
        profile_product(
            nama_norm=r["nama_norm"],
            clean_spec=r["clean_spec"],
            paket_context=r["nama_paket"],
            harga=r["harga"] if pd.notna(r["harga"]) else None,
            kapasitas_kg=r["kapasitas_kg"] if pd.notna(r["kapasitas_kg"]) else None,
            daya_watt=r["daya_watt"] if pd.notna(r["daya_watt"]) else None,
            daya_kva=r["daya_kva"] if pd.notna(r["daya_kva"]) else None,
            is_query=True,
        )
        for _, r in queries_df.iterrows()
    ]
    c_profiles = [
        profile_product(
            nama_norm=nm,
            clean_spec=cs,
            kategori=f"{k1} {k2} {k3}",
            harga=h if pd.notna(h) else None,
            kapasitas_kg=kg if pd.notna(kg) else None,
            daya_watt=dw if pd.notna(dw) else None,
            daya_kva=dk if pd.notna(dk) else None,
            is_query=False,
        )
        for nm, cs, k1, k2, k3, h, kg, dw, dk in zip(
            candidates_df["nama_norm"],
            candidates_df["clean_spec"],
            candidates_df["kategori_lv1"],
            candidates_df["kategori_lv2"],
            candidates_df["kategori_lv3"],
            candidates_df["harga"],
            candidates_df["kapasitas_kg"],
            candidates_df["daya_watt"],
            candidates_df["daya_kva"],
        )
    ]

    for col in ("jenis_transaksi", "objek_utama", "domain_industri", "fungsi_utama", "skala"):
        queries_df[col] = [p[col] for p in q_profiles]
        candidates_df[col] = [p[col] for p in c_profiles]
    queries_df["konsep_fungsi"] = [", ".join(p["konsep_fungsi"]) for p in q_profiles]
    candidates_df["konsep_fungsi"] = [", ".join(p["konsep_fungsi"]) for p in c_profiles]
    queries_df["material_input"] = [", ".join(p["material_input"]) for p in q_profiles]
    candidates_df["material_input"] = [", ".join(p["material_input"]) for p in c_profiles]

    print("[3/4] Menjalankan Hybrid Retrieval + Filter + Grading (Tahap 3–5 MVP)...")
    matches_df, filtered_df = run_hybrid_matching(
        queries_df, candidates_df, q_profiles, c_profiles
    )

    elapsed = time.perf_counter() - t0
    print(f"[4/4] Menyimpan output ke {output_dir} ...")

    queries_df.to_csv(output_dir / "clean_queries.csv", index=False, encoding="utf-8-sig")
    (output_dir / "clean_queries.json").write_text(
        json.dumps(
            [
                {
                    "produk_id": queries_df.iloc[i]["produk_id"],
                    "nama_produk": queries_df.iloc[i]["nama_produk"],
                    "functional_profile": {
                        k: v for k, v in q_profiles[i].items() if k not in {"function_text", "spec_text"}
                    },
                }
                for i in range(len(queries_df))
            ],
            ensure_ascii=False,
            indent=2,
        ),
        encoding="utf-8",
    )
    candidates_df.to_csv(output_dir / "clean_candidates.csv", index=False, encoding="utf-8-sig")

    summary_rows = [
        {"metrik": "Waktu eksekusi (detik)", "nilai": round(elapsed, 2)},
        {"metrik": "Baris query mentah", "nilai": q_stats["raw_query_rows"]},
        {"metrik": "Produk query unik", "nilai": q_stats["unique_query_products"]},
        {"metrik": "Baris kandidat mentah", "nilai": c_stats["raw_candidate_rows"]},
        {"metrik": "Produk kandidat unik", "nilai": c_stats["unique_candidate_products"]},
        {"metrik": "Pengurangan duplikasi kandidat (%)", "nilai": c_stats["dedup_reduction_pct"]},
        {"metrik": "Total pasangan Top-10", "nilai": len(matches_df)},
        {"metrik": "Sampel noise tersaring", "nilai": len(filtered_df)},
    ]
    for k, v in candidates_df["jenis_transaksi"].value_counts().items():
        summary_rows.append({"metrik": f"Kandidat jenis_transaksi={k}", "nilai": int(v)})
    if len(matches_df):
        for k, v in matches_df["match_grade"].value_counts().items():
            summary_rows.append({"metrik": f"Match grade={k}", "nilai": int(v)})

    summary_df = pd.DataFrame(summary_rows)
    excel_out = output_dir / "mvp_matches_top10.xlsx"
    with pd.ExcelWriter(excel_out, engine="openpyxl") as writer:
        summary_df.to_excel(writer, sheet_name="Summary", index=False)
        matches_df.to_excel(writer, sheet_name="Top 10 Matches", index=False)
        filtered_df.to_excel(writer, sheet_name="Filtered Out Noise", index=False)
        queries_df.to_excel(writer, sheet_name="Query Profiles", index=False)

    report_md = build_report_markdown(
        q_stats, c_stats, queries_df, candidates_df, matches_df, filtered_df, elapsed
    )
    (output_dir / "mvp_report.md").write_text(report_md, encoding="utf-8")

    print(f"      Selesai dalam {elapsed:.2f} detik!")
    print(f"      - {excel_out}")
    print(f"      - {output_dir / 'mvp_report.md'}")


if __name__ == "__main__":
    main()
