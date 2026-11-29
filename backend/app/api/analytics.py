"""Aggregated analytics for dashboards."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Query

from backend.app.api.deps import get_db
from backend.app.services.system_service import analytics_overview
from backend.app.storage.database import Database

router = APIRouter(tags=["analytics"])


@router.get(
    "/analytics/overview",
    response_model=dict,
    summary="Collision, completion, latency and safety aggregates",
)
def overview(limit: int = Query(default=500, ge=1, le=2000), db: Database = Depends(get_db)):
    return analytics_overview(db, limit=limit)
