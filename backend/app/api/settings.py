"""Application settings stored in the local database."""

from __future__ import annotations

from fastapi import APIRouter, Depends

from backend.app.api.deps import get_db
from backend.app.core.errors import APIError
from backend.app.schemas.requests import SettingsPayload
from backend.app.schemas.responses import SettingsResponse
from backend.app.storage import repositories as repo
from backend.app.storage.database import DEFAULT_SETTINGS, Database

router = APIRouter(tags=["settings"])


@router.get("/settings", response_model=SettingsResponse, summary="Read application settings")
def get_settings(db: Database = Depends(get_db)):
    return {"settings": repo.get_settings(db)}


@router.put("/settings", response_model=SettingsResponse, summary="Update application settings")
def update_settings(payload: SettingsPayload, db: Database = Depends(get_db)):
    values = payload.model_dump(exclude_none=True)
    unknown = sorted(set(values) - set(DEFAULT_SETTINGS))
    if unknown:
        raise APIError(422, "invalid_settings", "Unknown settings keys.", unknown)
    return {"settings": repo.set_settings(db, values)}
