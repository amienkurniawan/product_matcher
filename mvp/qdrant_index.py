"""Embed seluruh produk dari PostgreSQL dan upsert ke Qdrant (Hybrid: dense multilingual + BM25).

Mendukung mode incremental/resumable: hanya memproses produk dengan
embedding_status != 'done' (kecuali dijalankan dengan --reindex).
"""

from __future__ import annotations

import argparse
import os
import time
from pathlib import Path
from typing import Any

import psycopg2
from psycopg2.extras import execute_values
from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient, models

ROOT_DIR = Path(__file__).resolve().parent.parent
DEFAULT_CACHE_DIR = str(ROOT_DIR / "data" / "model_cache")
DEFAULT_COLLECTION = os.getenv("QDRANT_COLLECTION", "products_multilingual")
DEFAULT_DENSE_MODEL = os.getenv(
    "EMBEDDING_MODEL_NAME",
    "sentence-transformers/paraphrase-multilingual-MiniLM-L12-v2",
)
DEFAULT_SPARSE_MODEL = "Qdrant/bm25"


def get_pg_conn() -> psycopg2.extensions.connection:
    return psycopg2.connect(
        host=os.getenv("POSTGRES_HOST", "127.0.0.1"),
        port=int(os.getenv("POSTGRES_HOST_PORT", "5433")),
        dbname=os.getenv("POSTGRES_DB", "product_matcher_db"),
        user=os.getenv("POSTGRES_USER", "admin"),
        password=os.getenv("POSTGRES_PASSWORD", "admin123"),
    )


def get_qdrant_client() -> QdrantClient:
    host = os.getenv("QDRANT_HOST", "127.0.0.1")
    if host == "qdrant":
        host = "127.0.0.1"
    port = int(os.getenv("QDRANT_PORT", "6333"))
    return QdrantClient(host=host, port=port, timeout=60)


def ensure_collection(client: QdrantClient, collection_name: str, vector_dim: int, recreate: bool = False) -> None:
    if recreate and client.collection_exists(collection_name):
        client.delete_collection(collection_name)
        print(f"Collection '{collection_name}' lama dihapus (--recreate).")

    if not client.collection_exists(collection_name):
        client.create_collection(
            collection_name=collection_name,
            vectors_config={
                "dense": models.VectorParams(
                    size=vector_dim,
                    distance=models.Distance.COSINE,
                )
            },
            sparse_vectors_config={
                "bm25": models.SparseVectorParams(),
            },
        )
        print(f"Collection '{collection_name}' dibuat (dense={vector_dim} cosine + sparse bm25).")

    for field in ("source_type", "jenis_transaksi", "skala", "konsep_fungsi"):
        client.create_payload_index(
            collection_name=collection_name,
            field_name=field,
            field_schema=models.PayloadSchemaType.KEYWORD,
        )


def build_dense_text(row: dict[str, Any]) -> str:
    """Bangun teks representasi semantik open-domain (nama + profil fungsi + deskripsi bersih)."""
    fp = row["functional_profile"] or {}
    parts: list[str] = [row["product_name"] or ""]
    if row["category_name"]:
        parts.append(f"kategori: {row['category_name']}")
    if fp.get("jenis_transaksi"):
        parts.append(f"jenis: {fp['jenis_transaksi']}")
    if fp.get("domain_industri") and fp["domain_industri"] != "umum / belum spesifik":
        parts.append(f"domain: {fp['domain_industri']}")
    if fp.get("fungsi_utama"):
        parts.append(f"fungsi: {fp['fungsi_utama']}")
    if fp.get("skala") and fp["skala"] != "tidak_diketahui":
        parts.append(f"skala: {fp['skala']}")
    if row["clean_description"]:
        parts.append(row["clean_description"][:350])
    return " | ".join(p for p in parts if p).strip()


def build_sparse_text(row: dict[str, Any]) -> str:
    parts = [
        row["product_name"] or "",
        row["sku_or_part_number"] or "",
        (row["clean_description"] or "")[:350],
    ]
    return " ".join(p for p in parts if p).strip()


def fetch_products(conn: psycopg2.extensions.connection, only_pending: bool, limit: int | None = None) -> list[dict[str, Any]]:
    where = "WHERE p.embedding_status <> 'done'" if only_pending else ""
    limit_sql = f"LIMIT {int(limit)}" if limit else ""
    query = f"""
        SELECT
            p.id,
            p.external_product_id,
            p.source_type,
            p.product_name,
            p.sku_or_part_number,
            p.clean_description,
            p.price,
            p.product_url,
            p.jenis_transaksi,
            p.skala,
            p.konsep_fungsi,
            p.functional_profile,
            c.company_name,
            cat.category_name,
            u.unit_name
        FROM products p
        LEFT JOIN companies c ON c.id = p.company_id
        LEFT JOIN categories cat ON cat.id = p.category_id
        LEFT JOIN product_units u ON u.id = p.product_unit_id
        {where}
        ORDER BY p.id
        {limit_sql}
    """
    with conn.cursor() as cur:
        cur.execute(query)
        cols = [d[0] for d in cur.description]
        return [dict(zip(cols, r)) for r in cur.fetchall()]


def main() -> None:
    parser = argparse.ArgumentParser(description="Index produk PostgreSQL ke Qdrant (hybrid dense + BM25).")
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    parser.add_argument("--model", default=DEFAULT_DENSE_MODEL)
    parser.add_argument("--sparse-model", default=DEFAULT_SPARSE_MODEL)
    parser.add_argument("--cache-dir", default=DEFAULT_CACHE_DIR)
    parser.add_argument("--batch-size", type=int, default=64)
    parser.add_argument("--threads", type=int, default=None, help="Jumlah thread ONNX CPU")
    parser.add_argument("--limit", type=int, default=None)
    parser.add_argument("--reindex", action="store_true", help="Re-embed seluruh produk (bukan hanya pending)")
    parser.add_argument("--recreate", action="store_true", help="Hapus & buat ulang collection Qdrant")
    args = parser.parse_args()

    Path(args.cache_dir).mkdir(parents=True, exist_ok=True)
    t0 = time.perf_counter()

    print(f"[1/4] Memuat model dense '{args.model}' & sparse '{args.sparse_model}' (cache: {args.cache_dir})...")
    dense_model = TextEmbedding(model_name=args.model, cache_dir=args.cache_dir, threads=args.threads)
    sparse_model = SparseTextEmbedding(model_name=args.sparse_model, cache_dir=args.cache_dir, threads=args.threads)
    # Deteksi dimensi vector dari hasil embedding uji 1 teks singkat
    sample_vec = next(iter(dense_model.embed(["uji dimensi produk"])))
    vector_dim = len(sample_vec)
    print(f"      Model siap! dim={vector_dim} ({time.perf_counter() - t0:.1f}s)")

    print("[2/4] Menghubungkan ke Qdrant & PostgreSQL ...")
    qdrant = get_qdrant_client()
    ensure_collection(qdrant, args.collection, vector_dim, recreate=args.recreate)

    only_pending = not (args.reindex or args.recreate)
    with get_pg_conn() as conn:
        if args.recreate:
            with conn.cursor() as cur:
                cur.execute("UPDATE products SET embedding_status = 'pending', qdrant_point_id = NULL, embedded_at = NULL")
            conn.commit()

        rows = fetch_products(conn, only_pending=only_pending, limit=args.limit)
        total = len(rows)
        print(f"      Produk yang akan di-index: {total}")
        if total == 0:
            info = qdrant.get_collection(args.collection)
            print(f"      Tidak ada produk pending. Total points di Qdrant: {info.points_count}")
            return

        print(f"[3/4] Embedding & upsert batch_size={args.batch_size} ...")
        # Urutkan berdasarkan panjang teks agar padding batch minimal (jauh lebih cepat di CPU)
        rows.sort(key=lambda r: len(build_dense_text(r)))
        t_embed = time.perf_counter()
        done = 0
        for start in range(0, total, args.batch_size):
            batch = rows[start : start + args.batch_size]
            dense_texts = [build_dense_text(r) for r in batch]
            sparse_texts = [build_sparse_text(r) for r in batch]

            dense_vecs = list(dense_model.embed(dense_texts, batch_size=args.batch_size))
            sparse_vecs = list(sparse_model.embed(sparse_texts, batch_size=args.batch_size))

            points: list[models.PointStruct] = []
            pg_updates: list[tuple[str, int]] = []
            for r, dv, sv in zip(batch, dense_vecs, sparse_vecs):
                fp = r["functional_profile"] or {}
                payload = {
                    "pg_id": int(r["id"]),
                    "external_product_id": r["external_product_id"],
                    "source_type": r["source_type"],
                    "product_name": r["product_name"],
                    "company_name": r["company_name"],
                    "category_name": r["category_name"],
                    "unit_name": r["unit_name"],
                    "price": float(r["price"]) if r["price"] is not None else 0.0,
                    "product_url": r["product_url"],
                    "jenis_transaksi": r["jenis_transaksi"],
                    "skala": r["skala"],
                    "konsep_fungsi": r["konsep_fungsi"] or [],
                    "domain_industri": fp.get("domain_industri"),
                    "model_name": args.model,
                }
                points.append(
                    models.PointStruct(
                        id=int(r["id"]),
                        vector={
                            "dense": dv.tolist(),
                            "bm25": models.SparseVector(
                                indices=sv.indices.tolist(),
                                values=sv.values.tolist(),
                            ),
                        },
                        payload=payload,
                    )
                )
                pg_updates.append((str(r["id"]), int(r["id"])))

            qdrant.upsert(collection_name=args.collection, points=points, wait=True)

            with conn.cursor() as cur:
                execute_values(
                    cur,
                    """
                    UPDATE products AS p
                    SET qdrant_point_id = v.qid,
                        embedding_status = 'done',
                        embedded_at = CURRENT_TIMESTAMP
                    FROM (VALUES %s) AS v(qid, pid)
                    WHERE p.id = v.pid::bigint
                    """,
                    pg_updates,
                    page_size=200,
                )
            conn.commit()

            done += len(batch)
            if done % (args.batch_size * 10) == 0 or done == total:
                elapsed = time.perf_counter() - t_embed
                rate = done / max(elapsed, 0.001)
                eta = (total - done) / max(rate, 0.001)
                print(f"      Progress: {done}/{total} ({done*100/total:.1f}%) | {rate:.1f} prod/s | ETA {eta:.0f}s")

        info = qdrant.get_collection(args.collection)
        print(f"[4/4] Selesai! Total waktu: {time.perf_counter() - t0:.1f}s | Qdrant points_count={info.points_count}")


if __name__ == "__main__":
    main()
