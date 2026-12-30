"""Schema Pydantic untuk request dan response API."""

from __future__ import annotations

from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field


class ServiceStatus(BaseModel):
    ok: bool
    detail: str | None = None


class QdrantStatus(ServiceStatus):
    collection: str
    points_count: int | None = None


class HealthResponse(BaseModel):
    status: Literal["ok", "degraded"]
    version: str
    postgres: ServiceStatus
    qdrant: QdrantStatus


class SearchRequest(BaseModel):
    query: str = Field(..., min_length=1, max_length=500, description="Teks query bebas (ID/EN)")
    top_k: int = Field(default=10, ge=1, le=50)
    source_type: str = Field(default="external_inaproc", description="external_inaproc | internal_query | all")
    jenis_transaksi: str | None = Field(default="BARANG", description="Filter jenis transaksi, kosongkan untuk semua")
    skala: str | None = Field(default=None, description="industri | komersial | rumah_tangga")
    price_min: float | None = Field(default=None, ge=0)
    price_max: float | None = Field(default=None, ge=0)
    query_price: float | None = Field(default=None, gt=0, description="Harga pembanding opsional untuk menghitung price_flag")
    dedupe_by_name: bool = Field(default=True, description="Gabungkan duplikat nama produk identik antar penyedia")


class SearchResultItem(BaseModel):
    id: int
    external_product_id: str | None = None
    source_type: str
    product_name: str
    company_name: str | None = None
    category_name: str | None = None
    unit_name: str | None = None
    price: float
    product_url: str | None = None
    jenis_transaksi: str
    skala: str | None = None
    domain_industri: str | None = None
    konsep_fungsi: list[str] = Field(default_factory=list)
    clean_description: str | None = None
    score: float
    price_ratio: float | None = None
    price_flag: str | None = None
    duplicate_offer_count: int = 1


class SearchResponse(BaseModel):
    query: str
    total_returned: int
    collection: str
    model: str
    results: list[SearchResultItem]


class ProductSummary(BaseModel):
    id: int
    external_product_id: str | None = None
    source_type: str
    product_name: str
    company_name: str | None = None
    category_name: str | None = None
    unit_name: str | None = None
    price: float
    product_url: str | None = None
    jenis_transaksi: str
    skala: str | None = None
    konsep_fungsi: list[str] = Field(default_factory=list)
    embedding_status: str
    updated_at: datetime | None = None


class ProductDetail(ProductSummary):
    sku_or_part_number: str | None = None
    brand: str | None = None
    description: str | None = None
    clean_description: str | None = None
    functional_profile: dict[str, Any] | None = None
    metadata_extra: dict[str, Any] | None = None
    qdrant_point_id: str | None = None
    embedded_at: datetime | None = None
    created_at: datetime | None = None


class ProductListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[ProductSummary]


class MatchItem(BaseModel):
    id: int
    internal_product_id: int
    internal_product_name: str
    internal_price: float
    external_product_id: int
    external_product_name: str
    external_company_name: str | None = None
    external_price: float
    external_url: str | None = None
    rank_position: int | None = None
    function_score: float | None = None
    spec_score: float | None = None
    bm25_score: float | None = None
    penalty: float | None = None
    combined_score: float | None = None
    price_ratio: float | None = None
    price_flag: str | None = None
    match_method: str
    match_grade: str | None = None
    match_reason: str | None = None
    status: str
    notes: str | None = None
    updated_at: datetime | None = None


class MatchListResponse(BaseModel):
    total: int
    limit: int
    offset: int
    items: list[MatchItem]


class MatchReviewRequest(BaseModel):
    status: Literal["pending", "approved", "rejected", "needs_review"] | None = None
    match_grade: Literal["COCOK_LANGSUNG", "FUNGSI_SEJENIS", "KOMPONEN_TERKAIT", "TIDAK_COCOK"] | None = None
    notes: str | None = Field(default=None, max_length=2000)


class StatsResponse(BaseModel):
    products_by_source: dict[str, int]
    products_by_jenis: dict[str, int]
    embedding_status: dict[str, int]
    matches_by_status: dict[str, int]
    matches_by_grade: dict[str, int]
    companies_count: int
    categories_count: int
