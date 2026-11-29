"""V3 request schemas."""

from __future__ import annotations

from pydantic import BaseModel, Field

from backend.app.models.registry import DEFAULT_RUN_MODEL


class V3BenchmarkRequest(BaseModel):
    scenario_ids: list[str] = Field(min_length=1, max_length=10)
    seeds: int = Field(default=3, ge=1, le=10)
    seed_start: int = Field(default=0, ge=0, le=2**31 - 1)
    model_id: str = Field(default=DEFAULT_RUN_MODEL, max_length=120)
    profile_id: str | None = Field(default=None, max_length=120)
    name: str | None = Field(default=None, max_length=120)
