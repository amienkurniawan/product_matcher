"""CLI pencarian semantik hybrid (dense multilingual + BM25 via RRF) di Qdrant.

Contoh:
  python -m mvp.qdrant_search "mesin pencacah limbah plastik"
  python -m mvp.qdrant_search "electrical control panel for waste recycling" --jenis BARANG --top-k 5
  python -m mvp.qdrant_search "mesin pengering plastik industri" --source external_inaproc --jenis BARANG
"""

from __future__ import annotations

import argparse
import os

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient, models

from .qdrant_index import (
    DEFAULT_CACHE_DIR,
    DEFAULT_COLLECTION,
    DEFAULT_DENSE_MODEL,
    DEFAULT_SPARSE_MODEL,
    get_qdrant_client,
)


def hybrid_search(
    query: str,
    top_k: int = 10,
    source_type: str = "external_inaproc",
    jenis_transaksi: str | None = None,
    collection: str = DEFAULT_COLLECTION,
    model_name: str = DEFAULT_DENSE_MODEL,
    sparse_model_name: str = DEFAULT_SPARSE_MODEL,
    cache_dir: str = DEFAULT_CACHE_DIR,
    client: QdrantClient | None = None,
    dense_model: TextEmbedding | None = None,
    sparse_model: SparseTextEmbedding | None = None,
) -> list[models.ScoredPoint]:
    qdrant = client or get_qdrant_client()
    dm = dense_model or TextEmbedding(model_name=model_name, cache_dir=cache_dir)
    sm = sparse_model or SparseTextEmbedding(model_name=sparse_model_name, cache_dir=cache_dir)

    q_dense = next(iter(dm.embed([query]))).tolist()
    q_sparse = next(iter(sm.embed([query])))

    must_filters: list[models.Condition] = []
    if source_type and source_type != "all":
        must_filters.append(
            models.FieldCondition(key="source_type", match=models.MatchValue(value=source_type))
        )
    if jenis_transaksi:
        must_filters.append(
            models.FieldCondition(key="jenis_transaksi", match=models.MatchValue(value=jenis_transaksi))
        )
    q_filter = models.Filter(must=must_filters) if must_filters else None

    res = qdrant.query_points(
        collection_name=collection,
        prefetch=[
            models.Prefetch(
                query=q_dense,
                using="dense",
                limit=max(top_k * 5, 50),
                filter=q_filter,
            ),
            models.Prefetch(
                query=models.SparseVector(
                    indices=q_sparse.indices.tolist(),
                    values=q_sparse.values.tolist(),
                ),
                using="bm25",
                limit=max(top_k * 5, 50),
                filter=q_filter,
            ),
        ],
        query=models.FusionQuery(fusion=models.Fusion.RRF),
        limit=top_k,
        with_payload=True,
    )
    return res.points


def main() -> None:
    parser = argparse.ArgumentParser(description="Hybrid semantic search produk di Qdrant.")
    parser.add_argument("query", help="Teks query bebas (Indonesia / Inggris)")
    parser.add_argument("--top-k", type=int, default=5)
    parser.add_argument("--source", default="external_inaproc", help="external_inaproc | internal_query | all")
    parser.add_argument("--jenis", default=None, help="Filter jenis_transaksi, mis. BARANG")
    parser.add_argument("--collection", default=DEFAULT_COLLECTION)
    args = parser.parse_args()

    points = hybrid_search(
        query=args.query,
        top_k=args.top_k,
        source_type=args.source,
        jenis_transaksi=args.jenis,
        collection=args.collection,
    )
    print(f"\nQuery: {args.query!r} | filter source={args.source} jenis={args.jenis or 'ALL'}\n")
    for idx, p in enumerate(points, start=1):
        pl = p.payload or {}
        print(
            f"{idx}. [score={p.score:.4f}] {pl.get('product_name')} | "
            f"jenis={pl.get('jenis_transaksi')} | skala={pl.get('skala')} | "
            f"harga=Rp{pl.get('price', 0):,.0f} | penyedia={pl.get('company_name')}"
        )


if __name__ == "__main__":
    main()
