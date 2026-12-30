"""Service Qdrant & lazy-loaded FastEmbed (dense multilingual + BM25 RRF)."""

from __future__ import annotations

import threading
from functools import lru_cache
from typing import Any

from fastembed import SparseTextEmbedding, TextEmbedding
from qdrant_client import QdrantClient, models

from ..config import get_settings


class QdrantSearchService:
    def __init__(self) -> None:
        self.settings = get_settings()
        self.client = QdrantClient(
            host=self.settings.qdrant_host,
            port=self.settings.qdrant_port,
            timeout=30,
        )
        self._dense_model: TextEmbedding | None = None
        self._sparse_model: SparseTextEmbedding | None = None
        self._lock = threading.Lock()

    def _ensure_models(self) -> tuple[TextEmbedding, SparseTextEmbedding]:
        if self._dense_model is None or self._sparse_model is None:
            with self._lock:
                if self._dense_model is None:
                    self._dense_model = TextEmbedding(
                        model_name=self.settings.embedding_model_name,
                        cache_dir=self.settings.fastembed_cache_path,
                    )
                if self._sparse_model is None:
                    self._sparse_model = SparseTextEmbedding(
                        model_name=self.settings.sparse_model_name,
                        cache_dir=self.settings.fastembed_cache_path,
                    )
        return self._dense_model, self._sparse_model

    def health_check(self) -> tuple[bool, int | None, str | None]:
        try:
            col = self.settings.qdrant_collection
            if not self.client.collection_exists(col):
                return False, 0, f"Collection '{col}' not found"
            info = self.client.get_collection(col)
            return True, int(info.points_count or 0), None
        except Exception as exc:
            return False, None, str(exc)

    def hybrid_search(
        self,
        query: str,
        limit: int = 10,
        source_type: str = "external_inaproc",
        jenis_transaksi: str | None = None,
        skala: str | None = None,
        price_min: float | None = None,
        price_max: float | None = None,
    ) -> list[dict[str, Any]]:
        dense_model, sparse_model = self._ensure_models()
        q_dense = next(iter(dense_model.embed([query]))).tolist()
        q_sparse = next(iter(sparse_model.embed([query])))

        must_filters: list[models.Condition] = []
        if source_type and source_type != "all":
            must_filters.append(
                models.FieldCondition(key="source_type", match=models.MatchValue(value=source_type))
            )
        if jenis_transaksi:
            must_filters.append(
                models.FieldCondition(key="jenis_transaksi", match=models.MatchValue(value=jenis_transaksi))
            )
        if skala:
            must_filters.append(
                models.FieldCondition(key="skala", match=models.MatchValue(value=skala))
            )
        if price_min is not None or price_max is not None:
            must_filters.append(
                models.FieldCondition(
                    key="price",
                    range=models.Range(gte=price_min, lte=price_max),
                )
            )
        q_filter = models.Filter(must=must_filters) if must_filters else None

        prefetch_limit = max(limit * 5, 50)
        res = self.client.query_points(
            collection_name=self.settings.qdrant_collection,
            prefetch=[
                models.Prefetch(
                    query=q_dense,
                    using="dense",
                    limit=prefetch_limit,
                    filter=q_filter,
                ),
                models.Prefetch(
                    query=models.SparseVector(
                        indices=q_sparse.indices.tolist(),
                        values=q_sparse.values.tolist(),
                    ),
                    using="bm25",
                    limit=prefetch_limit,
                    filter=q_filter,
                ),
            ],
            query=models.FusionQuery(fusion=models.Fusion.RRF),
            limit=limit,
            with_payload=True,
        )
        return [
            {
                "id": int(p.id),
                "score": float(p.score),
                "payload": p.payload or {},
            }
            for p in res.points
        ]


@lru_cache
def get_qdrant_service() -> QdrantSearchService:
    return QdrantSearchService()
