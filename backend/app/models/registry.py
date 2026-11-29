"""AI model registry metadata (no fabricated accuracy claims)."""

from __future__ import annotations

import json
from functools import lru_cache
from pathlib import Path

REGISTRY_PATH = Path(__file__).resolve().parents[3] / "ai" / "model_registry" / "registry.json"


@lru_cache(maxsize=1)
def load_registry() -> tuple[dict, ...]:
    return tuple(json.loads(REGISTRY_PATH.read_text(encoding="utf-8"))["models"])


def model_by_id(model_id: str) -> dict | None:
    for model in load_registry():
        if model["id"] == model_id:
            return model
    return None


DEFAULT_RUN_MODEL = "model_stack_baseline_v1"
