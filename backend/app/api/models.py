"""AI model registry endpoints (demonstration vs validated status is explicit)."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app.api.deps import get_db
from backend.app.schemas.responses import AIModelResponse
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database

router = APIRouter(tags=["models"])


@router.get(
    "/models",
    response_model=list[AIModelResponse],
    summary="List AI modules, versions and validation status",
)
def list_models(db: Database = Depends(get_db)):
    return repo.models_with_versions(db)
