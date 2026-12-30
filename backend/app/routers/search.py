"""Endpoint pencarian semantik hybrid (Qdrant RRF + enrichment PostgreSQL)."""

from __future__ import annotations

import re

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..config import get_settings
from ..db import get_db
from ..schemas import SearchRequest, SearchResponse, SearchResultItem
from ..services.qdrant_service import get_qdrant_service

router = APIRouter(tags=["search"])


def _compute_price_flag(query_price: float | None, candidate_price: float) -> tuple[float | None, str | None]:
    if not query_price or query_price <= 0:
        return None, None
    if candidate_price <= 0:
        return None, "HARGA_KOSONG"
    ratio = round(candidate_price / query_price, 4)
    if ratio < 0.25:
        return ratio, "CEK_JAUH_LEBIH_RENDAH"
    if ratio > 3.0:
        return ratio, "CEK_JAUH_LEBIH_TINGGI"
    return ratio, "WAJAR"


def _norm_name(name: str) -> str:
    return re.sub(r"\s+", " ", (name or "").strip().lower())


@router.post("/search", response_model=SearchResponse)
def search_products(req: SearchRequest, db: Session = Depends(get_db)) -> SearchResponse:
    settings = get_settings()
    svc = get_qdrant_service()

    fetch_limit = req.top_k * 3 if req.dedupe_by_name else req.top_k
    try:
        hits = svc.hybrid_search(
            query=req.query,
            limit=fetch_limit,
            source_type=req.source_type,
            jenis_transaksi=req.jenis_transaksi,
            skala=req.skala,
            price_min=req.price_min,
            price_max=req.price_max,
        )
    except Exception as exc:
        raise HTTPException(status_code=503, detail=f"Qdrant search failed: {exc}") from exc

    if not hits:
        return SearchResponse(
            query=req.query,
            total_returned=0,
            collection=settings.qdrant_collection,
            model=settings.embedding_model_name,
            results=[],
        )

    ids = [h["id"] for h in hits]
    rows = db.execute(
        text(
            """
            SELECT
                p.id,
                p.external_product_id,
                p.source_type,
                p.product_name,
                c.company_name,
                cat.category_name,
                u.unit_name,
                p.price,
                p.product_url,
                p.jenis_transaksi,
                p.skala,
                p.konsep_fungsi,
                p.clean_description,
                p.functional_profile->>'domain_industri' AS domain_industri
            FROM products p
            LEFT JOIN companies c ON c.id = p.company_id
            LEFT JOIN categories cat ON cat.id = p.category_id
            LEFT JOIN product_units u ON u.id = p.product_unit_id
            WHERE p.id = ANY(:ids)
            """
        ),
        {"ids": ids},
    ).mappings().all()
    pg_map = {int(r["id"]): dict(r) for r in rows}

    results: list[SearchResultItem] = []
    seen_names: dict[str, SearchResultItem] = {}

    for h in hits:
        row = pg_map.get(h["id"])
        if not row:
            continue
        price = float(row["price"] or 0.0)
        ratio, flag = _compute_price_flag(req.query_price, price)
        item = SearchResultItem(
            id=int(row["id"]),
            external_product_id=row["external_product_id"],
            source_type=row["source_type"],
            product_name=row["product_name"],
            company_name=row["company_name"],
            category_name=row["category_name"],
            unit_name=row["unit_name"],
            price=price,
            product_url=row["product_url"],
            jenis_transaksi=row["jenis_transaksi"],
            skala=row["skala"],
            domain_industri=row["domain_industri"],
            konsep_fungsi=list(row["konsep_fungsi"] or []),
            clean_description=row["clean_description"],
            score=round(h["score"], 4),
            price_ratio=ratio,
            price_flag=flag,
            duplicate_offer_count=1,
        )

        if req.dedupe_by_name:
            key = _norm_name(item.product_name)
            if key in seen_names:
                seen_names[key].duplicate_offer_count += 1
                continue
            seen_names[key] = item

        results.append(item)
        if len(results) >= req.top_k:
            break

    return SearchResponse(
        query=req.query,
        total_returned=len(results),
        collection=settings.qdrant_collection,
        model=settings.embedding_model_name,
        results=results,
    )
