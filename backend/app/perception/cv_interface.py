"""Documented interface for future computer-vision models.

No pretrained weights are bundled. `backend_status()` reports exactly which
optional runtimes are importable so the UI can label models as available or
unavailable without pretending a detector is running.
"""

from __future__ import annotations

import importlib.util
from dataclasses import dataclass, field
from typing import Protocol, runtime_checkable


@dataclass
class CameraFrame:
    timestamp_s: float
    width: int
    height: int
    image: object = None
    camera_id: str = "front"
    metadata: dict = field(default_factory=dict)


@dataclass
class CvDetection:
    label: str
    confidence: float
    x: float
    y: float
    heading: float = 0.0
    length: float = 4.0
    width: float = 1.8
    source: str = "cv_model"


@runtime_checkable
class CVModelInterface(Protocol):
    name: str
    version: str

    def detect(self, frame: CameraFrame) -> list[CvDetection]:
        """Return detections in world-frame metres for the given camera frame."""


def backend_status() -> dict:
    def installed(module: str) -> bool:
        return importlib.util.find_spec(module) is not None

    return {
        "opencv": installed("cv2"),
        "torch": installed("torch"),
        "ultralytics": installed("ultralytics"),
        "numpy": installed("numpy"),
        "implementation": "simulation_ground_truth",
        "note": (
            "No CV weights are bundled. The perception engine uses simulation "
            "ground truth or a clearly labelled demonstration mode."
        ),
    }
