"""Virtual vehicle profile registry. All vehicles are simulated only."""

from __future__ import annotations

from fastapi import APIRouter, Depends, Response, status

from backend.app.api.deps import get_db
from backend.app.schemas.requests import VehicleProfileRequest
from backend.app.schemas.responses import VehicleProfileResponse
from backend.app.storage import repositories as repo
from backend.app.storage.database import Database

router = APIRouter(tags=["vehicles"])


@router.get(
    "/vehicles",
    response_model=list[VehicleProfileResponse],
    summary="List simulated vehicle profiles",
)
def list_vehicles(db: Database = Depends(get_db)):
    return repo.list_vehicle_profiles(db)


@router.get(
    "/vehicles/{profile_id}",
    response_model=VehicleProfileResponse,
    summary="Get a simulated vehicle profile",
)
def get_vehicle(profile_id: str, db: Database = Depends(get_db)):
    return repo.get_vehicle_profile(db, profile_id)


@router.post(
    "/vehicles",
    response_model=VehicleProfileResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a custom simulated vehicle profile",
)
def create_vehicle(payload: VehicleProfileRequest, db: Database = Depends(get_db)):
    return repo.create_vehicle_profile(db, payload.model_dump())


@router.put(
    "/vehicles/{profile_id}",
    response_model=VehicleProfileResponse,
    summary="Update a custom simulated vehicle profile",
)
def update_vehicle(profile_id: str, payload: VehicleProfileRequest, db: Database = Depends(get_db)):
    return repo.update_vehicle_profile(db, profile_id, payload.model_dump())


@router.delete(
    "/vehicles/{profile_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a custom simulated vehicle profile",
)
def delete_vehicle(profile_id: str, db: Database = Depends(get_db)):
    repo.delete_vehicle_profile(db, profile_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)
