"""Endpoint katalog produk & detail dari PostgreSQL."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import ProductDetail, ProductListResponse, ProductSummary

router = APIRouter(prefix="/products", tags=["products"])


@router.get("", response_model=ProductListResponse)
def list_products(
    q: str | None = Query(default=None, description="Cari potongan nama produk"),
    source_type: str | None = Query(default=None),
    jenis_transaksi: str | None = Query(default=None),
    skala: str | None = Query(default=None),
    embedding_status: str | None = Query(default=None),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> ProductListResponse:
    clauses: list[str] = []
    params: dict[str, object] = {"limit": limit, "offset": offset}

    if q:
        clauses.append("p.product_name ILIKE :q")
        params["q"] = f"%{q}%"
    if source_type:
        clauses.append("p.source_type = :source_type")
        params["source_type"] = source_type
    if jenis_transaksi:
        clauses.append("p.jenis_transaksi = :jenis_transaksi")
        params["jenis_transaksi"] = jenis_transaksi
    if skala:
        clauses.append("p.skala = :skala")
        params["skala"] = skala
    if embedding_status:
        clauses.append("p.embedding_status = :embedding_status")
        params["embedding_status"] = embedding_status

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    total = db.execute(
        text(f"SELECT count(*) FROM products p {where_sql}"), params
    ).scalar_one()

    rows = db.execute(
        text(
            f"""
            SELECT
                p.id, p.external_product_id, p.source_type, p.product_name,
                c.company_name, cat.category_name, u.unit_name,
                p.price, p.product_url, p.jenis_transaksi, p.skala,
                p.konsep_fungsi, p.embedding_status, p.updated_at
            FROM products p
            LEFT JOIN companies c ON c.id = p.company_id
            LEFT JOIN categories cat ON cat.id = p.category_id
            LEFT JOIN product_units u ON u.id = p.product_unit_id
            {where_sql}
            ORDER BY p.id
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings().all()

    items = [
        ProductSummary(
            **{
                **dict(r),
                "price": float(r["price"] or 0.0),
                "konsep_fungsi": list(r["konsep_fungsi"] or []),
            }
        )
        for r in rows
    ]
    return ProductListResponse(total=int(total), limit=limit, offset=offset, items=items)


@router.get("/{product_id}", response_model=ProductDetail)
def get_product(product_id: int, db: Session = Depends(get_db)) -> ProductDetail:
    row = db.execute(
        text(
            """
            SELECT
                p.id, p.external_product_id, p.source_type, p.product_name,
                p.sku_or_part_number, p.brand, p.description, p.clean_description,
                c.company_name, cat.category_name, u.unit_name,
                p.price, p.product_url, p.jenis_transaksi, p.skala,
                p.konsep_fungsi, p.functional_profile, p.metadata_extra,
                p.qdrant_point_id, p.embedding_status, p.embedded_at,
                p.created_at, p.updated_at
            FROM products p
            LEFT JOIN companies c ON c.id = p.company_id
            LEFT JOIN categories cat ON cat.id = p.category_id
            LEFT JOIN product_units u ON u.id = p.product_unit_id
            WHERE p.id = :pid
            """
        ),
        {"pid": product_id},
    ).mappings().first()

    if not row:
        raise HTTPException(status_code=404, detail=f"Product {product_id} not found")

    return ProductDetail(
        **{
            **dict(row),
            "price": float(row["price"] or 0.0),
            "konsep_fungsi": list(row["konsep_fungsi"] or []),
        }
    )
