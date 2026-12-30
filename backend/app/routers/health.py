"""Endpoint health check PostgreSQL dan Qdrant."""

from fastapi import APIRouter

from ..config import get_settings
from ..db import check_postgres
from ..schemas import HealthResponse, QdrantStatus, ServiceStatus
from ..services.qdrant_service import get_qdrant_service

router = APIRouter(tags=["health"])


@router.get("/health", response_model=HealthResponse)
def health() -> HealthResponse:
    settings = get_settings()
    pg_ok, pg_err = check_postgres()
    qd_ok, points_count, qd_err = get_qdrant_service().health_check()
    overall = "ok" if (pg_ok and qd_ok) else "degraded"
    return HealthResponse(
        status=overall,
        version=settings.app_version,
        postgres=ServiceStatus(ok=pg_ok, detail=pg_err),
        qdrant=QdrantStatus(
            ok=qd_ok,
            detail=qd_err,
            collection=settings.qdrant_collection,
            points_count=points_count,
        ),
    )
