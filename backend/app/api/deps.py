"""Shared FastAPI dependencies backed by application state."""

from __future__ import annotations

from fastapi import Request

from backend.app.core.config import Settings
from backend.app.services.simulation_service import SimulationService
from backend.app.storage.database import Database


def get_db(request: Request) -> Database:
    return request.app.state.db


def get_app_settings(request: Request) -> Settings:
    return request.app.state.settings


def get_simulation(request: Request) -> SimulationService:
    return request.app.state.simulation
