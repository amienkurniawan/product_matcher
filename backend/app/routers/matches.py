"""Endpoint daftar hasil matching, review/approve manual, dan statistik ringkas."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy import text
from sqlalchemy.orm import Session

from ..db import get_db
from ..schemas import MatchItem, MatchListResponse, MatchReviewRequest, StatsResponse

router = APIRouter(tags=["matches"])


def _row_to_match(r) -> MatchItem:
    d = dict(r)
    for k in (
        "internal_price",
        "external_price",
        "function_score",
        "spec_score",
        "bm25_score",
        "penalty",
        "combined_score",
        "price_ratio",
    ):
        if d.get(k) is not None:
            d[k] = float(d[k])
    return MatchItem(**d)


@router.get("/matches", response_model=MatchListResponse)
def list_matches(
    internal_product_id: int | None = Query(default=None),
    status: str | None = Query(default=None),
    match_grade: str | None = Query(default=None),
    price_flag: str | None = Query(default=None),
    min_score: float | None = Query(default=None, ge=0, le=1),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
) -> MatchListResponse:
    clauses: list[str] = []
    params: dict[str, object] = {"limit": limit, "offset": offset}

    if internal_product_id is not None:
        clauses.append("m.internal_product_id = :ipid")
        params["ipid"] = internal_product_id
    if status:
        clauses.append("m.status = :status")
        params["status"] = status
    if match_grade:
        clauses.append("m.match_grade = :match_grade")
        params["match_grade"] = match_grade
    if price_flag:
        clauses.append("m.price_flag = :price_flag")
        params["price_flag"] = price_flag
    if min_score is not None:
        clauses.append("m.combined_score >= :min_score")
        params["min_score"] = min_score

    where_sql = f"WHERE {' AND '.join(clauses)}" if clauses else ""

    total = db.execute(
        text(f"SELECT count(*) FROM product_matches m {where_sql}"), params
    ).scalar_one()

    rows = db.execute(
        text(
            f"""
            SELECT
                m.id,
                m.internal_product_id,
                q.product_name AS internal_product_name,
                q.price AS internal_price,
                m.external_product_id,
                e.product_name AS external_product_name,
                ec.company_name AS external_company_name,
                e.price AS external_price,
                e.product_url AS external_url,
                m.rank_position,
                m.function_score,
                m.spec_score,
                m.bm25_score,
                m.penalty,
                m.combined_score,
                m.price_ratio,
                m.price_flag,
                m.match_method,
                m.match_grade,
                m.match_reason,
                m.status,
                m.notes,
                m.updated_at
            FROM product_matches m
            JOIN products q ON q.id = m.internal_product_id
            JOIN products e ON e.id = m.external_product_id
            LEFT JOIN companies ec ON ec.id = e.company_id
            {where_sql}
            ORDER BY q.product_name, m.rank_position NULLS LAST, m.combined_score DESC NULLS LAST
            LIMIT :limit OFFSET :offset
            """
        ),
        params,
    ).mappings().all()

    return MatchListResponse(
        total=int(total),
        limit=limit,
        offset=offset,
        items=[_row_to_match(r) for r in rows],
    )


@router.patch("/matches/{match_id}", response_model=MatchItem)
def review_match(
    match_id: int,
    payload: MatchReviewRequest,
    db: Session = Depends(get_db),
) -> MatchItem:
    updates: list[str] = []
    params: dict[str, object] = {"mid": match_id}

    if payload.status is not None:
        updates.append("status = :status")
        params["status"] = payload.status
    if payload.match_grade is not None:
        updates.append("match_grade = :match_grade")
        params["match_grade"] = payload.match_grade
    if payload.notes is not None:
        updates.append("notes = :notes")
        params["notes"] = payload.notes

    if not updates:
        raise HTTPException(status_code=400, detail="No fields provided to update")

    updated = db.execute(
        text(f"UPDATE product_matches SET {', '.join(updates)} WHERE id = :mid RETURNING id"),
        params,
    ).first()
    if not updated:
        raise HTTPException(status_code=404, detail=f"Match {match_id} not found")
    db.commit()

    row = db.execute(
        text(
            """
            SELECT
                m.id, m.internal_product_id, q.product_name AS internal_product_name,
                q.price AS internal_price, m.external_product_id,
                e.product_name AS external_product_name, ec.company_name AS external_company_name,
                e.price AS external_price, e.product_url AS external_url,
                m.rank_position, m.function_score, m.spec_score, m.bm25_score,
                m.penalty, m.combined_score, m.price_ratio, m.price_flag,
                m.match_method, m.match_grade, m.match_reason, m.status, m.notes, m.updated_at
            FROM product_matches m
            JOIN products q ON q.id = m.internal_product_id
            JOIN products e ON e.id = m.external_product_id
            LEFT JOIN companies ec ON ec.id = e.company_id
            WHERE m.id = :mid
            """
        ),
        {"mid": match_id},
    ).mappings().one()
    return _row_to_match(row)


@router.get("/stats", response_model=StatsResponse)
def get_stats(db: Session = Depends(get_db)) -> StatsResponse:
    def kv(sql: str) -> dict[str, int]:
        return {str(k or "unknown"): int(v) for k, v in db.execute(text(sql)).all()}

    return StatsResponse(
        products_by_source=kv("SELECT source_type, count(*) FROM products GROUP BY source_type"),
        products_by_jenis=kv("SELECT jenis_transaksi, count(*) FROM products GROUP BY jenis_transaksi"),
        embedding_status=kv("SELECT embedding_status, count(*) FROM products GROUP BY embedding_status"),
        matches_by_status=kv("SELECT status, count(*) FROM product_matches GROUP BY status"),
        matches_by_grade=kv("SELECT match_grade, count(*) FROM product_matches GROUP BY match_grade"),
        companies_count=int(db.execute(text("SELECT count(*) FROM companies")).scalar_one()),
        categories_count=int(db.execute(text("SELECT count(*) FROM categories")).scalar_one()),
    )
