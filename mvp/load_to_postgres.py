"""Memuat hasil bersih MVP (queries, candidates, dan Top-10 matches) ke PostgreSQL secara idempotent."""

from __future__ import annotations

import json
import os
import re
import time
from typing import Any

import pandas as pd
import psycopg2
from psycopg2.extras import Json, execute_values

from .config import OUTPUT_DIR

SOURCE_QUERY = "internal_query"
SOURCE_CANDIDATE = "external_inaproc"
MATCH_METHOD = "mvp_hybrid_tfidf_bm25"


def clean_str(val: Any, max_len: int | None = None) -> str | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    s = str(val).strip()
    if not s or s.lower() in {"nan", "none", "null"}:
        return None
    if max_len and len(s) > max_len:
        return s[:max_len]
    return s


def clean_num(val: Any) -> float | None:
    if val is None or (isinstance(val, float) and pd.isna(val)):
        return None
    try:
        num = float(val)
        return num if pd.notna(num) else None
    except (TypeError, ValueError):
        return None


def norm_label(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def parse_csv_list(val: Any) -> list[str]:
    s = clean_str(val)
    if not s:
        return []
    return [p.strip() for p in s.split(",") if p.strip()]


def build_functional_profile(row: pd.Series) -> dict[str, Any]:
    kap_kg = clean_num(row.get("kapasitas_kg"))
    daya_kva = clean_num(row.get("daya_kva"))
    daya_watt = clean_num(row.get("daya_watt"))
    return {
        "jenis_transaksi": clean_str(row.get("jenis_transaksi")) or "BARANG",
        "objek_utama": clean_str(row.get("objek_utama")),
        "konsep_fungsi": parse_csv_list(row.get("konsep_fungsi")),
        "domain_industri": clean_str(row.get("domain_industri")),
        "fungsi_utama": clean_str(row.get("fungsi_utama")),
        "material_input": parse_csv_list(row.get("material_input")),
        "skala": clean_str(row.get("skala")) or "tidak_diketahui",
        "kapasitas": f"{kap_kg:g} kg" if kap_kg else None,
        "daya": f"{daya_kva:g} kVA" if daya_kva else (f"{daya_watt:g} W" if daya_watt else None),
    }


def get_connection() -> psycopg2.extensions.connection:
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_HOST_PORT", "5433")),
        dbname=os.getenv("POSTGRES_DB", "product_matcher_db"),
        user=os.getenv("POSTGRES_USER", "admin"),
        password=os.getenv("POSTGRES_PASSWORD", "admin123"),
    )


def upsert_companies(cur, company_sources: dict[str, str]) -> dict[str, int]:
    rows = [(name, src) for name, src in company_sources.items()]
    if rows:
        execute_values(
            cur,
            """
            INSERT INTO companies (company_name, source)
            VALUES %s
            ON CONFLICT (company_name) DO UPDATE SET updated_at = CURRENT_TIMESTAMP
            """,
            rows,
            page_size=500,
        )
    cur.execute("SELECT company_name, id FROM companies")
    return {name: cid for name, cid in cur.fetchall()}


def upsert_units(cur, unit_names: set[str]) -> dict[str, int]:
    rows = [(u[:50], norm_label(u)[:50]) for u in sorted(unit_names) if u]
    if rows:
        execute_values(
            cur,
            """
            INSERT INTO product_units (unit_name, normalized_unit)
            VALUES %s
            ON CONFLICT (unit_name) DO NOTHING
            """,
            rows,
            page_size=200,
        )
    cur.execute("SELECT unit_name, id FROM product_units")
    return {name: uid for name, uid in cur.fetchall()}


def upsert_categories(cur, df: pd.DataFrame) -> dict[tuple[str | None, str | None, str | None], int]:
    """Bangun hierarki categories lv1 -> lv2 -> lv3 tanpa duplikasi."""
    cur.execute("SELECT id, parent_id, normalized_name FROM categories")
    cache: dict[tuple[int | None, str], int] = {
        (pid, nname): cid for cid, pid, nname in cur.fetchall()
    }

    def get_or_create(parent_id: int | None, raw_name: str | None) -> int | None:
        name = clean_str(raw_name, 255)
        if not name:
            return parent_id
        nname = norm_label(name)[:255]
        key = (parent_id, nname)
        if key in cache:
            return cache[key]
        cur.execute(
            "INSERT INTO categories (parent_id, category_name, normalized_name) VALUES (%s, %s, %s) RETURNING id",
            (parent_id, name, nname),
        )
        new_id = cur.fetchone()[0]
        cache[key] = new_id
        return new_id

    path_map: dict[tuple[str | None, str | None, str | None], int] = {}
    unique_paths = {
        (clean_str(l1), clean_str(l2), clean_str(l3))
        for l1, l2, l3 in zip(df["kategori_lv1"], df["kategori_lv2"], df["kategori_lv3"])
    }
    for l1, l2, l3 in sorted(unique_paths, key=lambda x: tuple(p or "" for p in x)):
        if not any((l1, l2, l3)):
            continue
        id1 = get_or_create(None, l1) if l1 else None
        id2 = get_or_create(id1, l2) if l2 else id1
        id3 = get_or_create(id2, l3) if l3 else id2
        if id3 is not None:
            path_map[(l1, l2, l3)] = id3
    return path_map


MAX_PRICE_DECIMAL = 9_999_999_999_999.99  # DECIMAL(15, 2)


def build_product_rows(
    df: pd.DataFrame,
    source_type: str,
    company_map: dict[str, int],
    unit_map: dict[str, int],
    category_map: dict[tuple[str | None, str | None, str | None], int] | None = None,
) -> list[tuple]:
    rows: list[tuple] = []
    for _, r in df.iterrows():
        ext_id = clean_str(r.get("produk_id"), 100)
        full_name = clean_str(r.get("nama_produk"))
        if not ext_id or not full_name:
            continue

        comp_name = clean_str(r.get("nama_penyedia"), 255)
        company_id = company_map.get(comp_name) if comp_name else None

        unit_name = clean_str(r.get("satuan"), 50)
        unit_id = unit_map.get(unit_name) if unit_name else None

        cat_id = None
        if category_map is not None:
            cat_key = (clean_str(r.get("kategori_lv1")), clean_str(r.get("kategori_lv2")), clean_str(r.get("kategori_lv3")))
            cat_id = category_map.get(cat_key)

        raw_price = clean_num(r.get("harga"))
        has_price = raw_price is not None and 0 < raw_price <= MAX_PRICE_DECIMAL
        price = round(raw_price, 2) if has_price else 0.0

        clean_desc = clean_str(r.get("clean_spec"))
        profile = build_functional_profile(r)
        konsep_list = profile["konsep_fungsi"]

        meta: dict[str, Any] = {
            "harga_tersedia": has_price,
            "nama_produk_asli": full_name if len(full_name) > 255 else None,
            "kapasitas_kg": clean_num(r.get("kapasitas_kg")),
            "kapasitas_liter": clean_num(r.get("kapasitas_liter")),
            "daya_watt": clean_num(r.get("daya_watt")),
            "daya_kva": clean_num(r.get("daya_kva")),
            "berat_gr": clean_num(r.get("berat_gr")),
            "dimensi": clean_str(r.get("dimensi")),
            "tipe_model": clean_str(r.get("tipe_model")),
        }
        if source_type == SOURCE_QUERY:
            meta["nama_paket"] = clean_str(r.get("nama_paket"))
            meta["status_paket"] = clean_str(r.get("status"))
        else:
            meta["source_sheets"] = clean_str(r.get("source_sheets"))
            meta["pernah_transaksi"] = bool(r.get("pernah_transaksi")) if pd.notna(r.get("pernah_transaksi")) else False
            meta["apakah_produk_tayang"] = clean_str(r.get("apakah_produk_tayang"))
            meta["nama_paket_asal"] = clean_str(r.get("nama_paket_asal"))
        meta = {k: v for k, v in meta.items() if v is not None}

        rows.append((
            company_id,
            cat_id,
            unit_id,
            full_name[:255],
            clean_str(r.get("tipe_model"), 100),
            clean_desc,
            clean_desc,
            price,
            clean_str(r.get("url_produk")),
            source_type,
            ext_id,
            profile["jenis_transaksi"][:30],
            profile["skala"][:30],
            konsep_list or None,
            Json(profile),
            Json(meta),
        ))
    return rows


def upsert_products(cur, rows: list[tuple]) -> None:
    if not rows:
        return
    execute_values(
        cur,
        """
        INSERT INTO products (
            company_id, category_id, product_unit_id, product_name,
            sku_or_part_number, description, clean_description, price,
            product_url, source_type, external_product_id,
            jenis_transaksi, skala, konsep_fungsi, functional_profile, metadata_extra
        )
        VALUES %s
        ON CONFLICT (source_type, external_product_id) DO UPDATE SET
            company_id = EXCLUDED.company_id,
            category_id = EXCLUDED.category_id,
            product_unit_id = EXCLUDED.product_unit_id,
            product_name = EXCLUDED.product_name,
            sku_or_part_number = EXCLUDED.sku_or_part_number,
            description = EXCLUDED.description,
            clean_description = EXCLUDED.clean_description,
            price = EXCLUDED.price,
            product_url = EXCLUDED.product_url,
            jenis_transaksi = EXCLUDED.jenis_transaksi,
            skala = EXCLUDED.skala,
            konsep_fungsi = EXCLUDED.konsep_fungsi,
            functional_profile = EXCLUDED.functional_profile,
            metadata_extra = EXCLUDED.metadata_extra,
            updated_at = CURRENT_TIMESTAMP
        """,
        rows,
        page_size=500,
    )


def upsert_matches(cur, matches_df: pd.DataFrame) -> int:
    cur.execute(
        "SELECT source_type, external_product_id, id FROM products WHERE source_type IN (%s, %s)",
        (SOURCE_QUERY, SOURCE_CANDIDATE),
    )
    id_map = {(src, ext_id): pid for src, ext_id, pid in cur.fetchall()}

    rows: list[tuple] = []
    for _, r in matches_df.iterrows():
        q_ext = clean_str(r.get("query_produk_id"))
        c_ext = clean_str(r.get("candidate_produk_id"))
        q_id = id_map.get((SOURCE_QUERY, q_ext))
        c_id = id_map.get((SOURCE_CANDIDATE, c_ext))
        if not q_id or not c_id or q_id == c_id:
            continue

        def d4(val: Any) -> float | None:
            n = clean_num(val)
            return round(n, 4) if n is not None else None

        rows.append((
            q_id,
            c_id,
            int(r["rank"]) if pd.notna(r.get("rank")) else None,
            d4(r.get("spec_score")),
            None,
            d4(r.get("function_score")),
            d4(r.get("spec_score")),
            d4(r.get("bm25_score")),
            d4(r.get("penalty")),
            d4(r.get("final_score")),
            d4(r.get("price_ratio")),
            clean_str(r.get("price_flag"), 40),
            MATCH_METHOD,
            clean_str(r.get("match_grade"), 40),
            clean_str(r.get("match_reason")),
            "pending",
        ))

    if rows:
        execute_values(
            cur,
            """
            INSERT INTO product_matches (
                internal_product_id, external_product_id, rank_position,
                text_score, image_score, function_score, spec_score,
                bm25_score, penalty, combined_score, price_ratio, price_flag,
                match_method, match_grade, match_reason, status
            )
            VALUES %s
            ON CONFLICT (internal_product_id, external_product_id) DO UPDATE SET
                rank_position = EXCLUDED.rank_position,
                text_score = EXCLUDED.text_score,
                function_score = EXCLUDED.function_score,
                spec_score = EXCLUDED.spec_score,
                bm25_score = EXCLUDED.bm25_score,
                penalty = EXCLUDED.penalty,
                combined_score = EXCLUDED.combined_score,
                price_ratio = EXCLUDED.price_ratio,
                price_flag = EXCLUDED.price_flag,
                match_method = EXCLUDED.match_method,
                match_grade = EXCLUDED.match_grade,
                match_reason = EXCLUDED.match_reason,
                updated_at = CURRENT_TIMESTAMP
            """,
            rows,
            page_size=200,
        )
    return len(rows)


def main() -> None:
    t0 = time.perf_counter()
    print("[1/5] Membaca hasil bersih MVP dari mvp/output/ ...")
    q_df = pd.read_csv(OUTPUT_DIR / "clean_queries.csv")
    c_df = pd.read_csv(OUTPUT_DIR / "clean_candidates.csv")
    m_df = pd.read_excel(OUTPUT_DIR / "mvp_matches_top10.xlsx", sheet_name="Top 10 Matches")
    print(f"      queries={len(q_df)}, candidates={len(c_df)}, matches={len(m_df)}")

    company_sources: dict[str, str] = {}
    for name in c_df["nama_penyedia"].map(lambda x: clean_str(x, 255)).dropna():
        company_sources.setdefault(name, "inaproc")
    for name in q_df["nama_penyedia"].map(lambda x: clean_str(x, 255)).dropna():
        company_sources[name] = "internal"

    unit_names: set[str] = set()
    for s in (q_df["satuan"], c_df["satuan"]):
        unit_names.update(s.map(lambda x: clean_str(x, 50)).dropna().tolist())

    print("[2/5] Menghubungkan ke PostgreSQL dan memuat companies, units, categories ...")
    with get_connection() as conn:
        with conn.cursor() as cur:
            company_map = upsert_companies(cur, company_sources)
            unit_map = upsert_units(cur, unit_names)
            category_map = upsert_categories(cur, c_df)

            print("[3/5] Memuat produk query & kandidat unik ke tabel products ...")
            q_rows = build_product_rows(q_df, SOURCE_QUERY, company_map, unit_map, None)
            c_rows = build_product_rows(c_df, SOURCE_CANDIDATE, company_map, unit_map, category_map)
            upsert_products(cur, q_rows)
            upsert_products(cur, c_rows)

            print("[4/5] Memuat hasil Top-10 matches ke tabel product_matches ...")
            loaded_matches = upsert_matches(cur, m_df)

            print("[5/5] Memverifikasi jumlah baris di PostgreSQL ...")
            cur.execute(
                """
                SELECT 'companies' AS tabel, count(*) FROM companies
                UNION ALL SELECT 'product_units', count(*) FROM product_units
                UNION ALL SELECT 'categories', count(*) FROM categories
                UNION ALL SELECT 'products (internal_query)', count(*) FROM products WHERE source_type = %s
                UNION ALL SELECT 'products (external_inaproc)', count(*) FROM products WHERE source_type = %s
                UNION ALL SELECT 'product_matches', count(*) FROM product_matches
                """,
                (SOURCE_QUERY, SOURCE_CANDIDATE),
            )
            counts = cur.fetchall()
        conn.commit()

    elapsed = time.perf_counter() - t0
    print(f"\nSelesai dalam {elapsed:.2f} detik! (loaded matches: {loaded_matches})")
    for tabel, cnt in counts:
        print(f"  - {tabel}: {cnt}")


if __name__ == "__main__":
    main()
