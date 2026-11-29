"""Camera perception input boundary for CARLA frames.

No trained model ships with this repository. The provider therefore reports
``NOT_INSTALLED`` and returns zero detections. It never invents predictions and
never accepts ground truth as an image prediction.
"""

from __future__ import annotations

from simulation.carla.decode import MeasurementError

MODEL_STATUSES = ("NOT_INSTALLED", "READY", "FAILED")


class CameraFrameProvider:
    def __init__(self, model=None, model_id: str = "none"):
        self.model = model
        self.model_id = model_id if model is not None else "none"

    def describe(self) -> dict:
        return {
            "provider": "carla_camera_frame_provider",
            "model_id": self.model_id,
            "model_status": "READY" if self.model is not None else "NOT_INSTALLED",
            "trained_model": self.model is not None,
            "note": (
                "No trained perception model is installed; detections stay empty."
                if self.model is None
                else "Model supplied by the caller."
            ),
            "data_source": "carla_live",
        }

    def infer(self, frame: dict) -> dict:
        if not frame or "_rgb" not in frame:
            raise MeasurementError("camera frame is missing decoded RGB bytes")
        if "ground_truth" in frame:
            raise ValueError("ground truth must never be passed as camera inference input")
        base = {
            "frame": frame.get("frame"),
            "timestamp": frame.get("timestamp"),
            "model_id": self.model_id,
            "inference_latency_ms": None,
            "detections": [],
            "data_source": "carla_live",
        }
        if self.model is None:
            return {**base, "model_status": "NOT_INSTALLED"}
        raise NotImplementedError(
            "A trained model was supplied but this boundary has no adapter for it yet."
        )


class GroundTruthEvaluator:
    """Separate evaluator: ground truth never flows into ``CameraFrameProvider``."""

    @staticmethod
    def iou(
        box_a: tuple[float, float, float, float], box_b: tuple[float, float, float, float]
    ) -> float:
        ax1, ay1, ax2, ay2 = box_a
        bx1, by1, bx2, by2 = box_b
        inter_w = max(0.0, min(ax2, bx2) - max(ax1, bx1))
        inter_h = max(0.0, min(ay2, by2) - max(ay1, by1))
        inter = inter_w * inter_h
        area_a = max(0.0, ax2 - ax1) * max(0.0, ay2 - ay1)
        area_b = max(0.0, bx2 - bx1) * max(0.0, by2 - by1)
        union = area_a + area_b - inter
        return 0.0 if union <= 0.0 else inter / union

    def evaluate(
        self, detections: list[dict], ground_truth: list[dict], iou_threshold: float = 0.5
    ) -> dict:
        matched = 0
        used: set[int] = set()
        for truth in ground_truth:
            truth_box = tuple(truth["bbox"])
            best_index, best_iou = None, iou_threshold
            for index, detection in enumerate(detections):
                if index in used:
                    continue
                score = self.iou(truth_box, tuple(detection["bbox"]))
                if score >= best_iou:
                    best_index, best_iou = index, score
            if best_index is not None:
                used.add(best_index)
                matched += 1
        precision = matched / len(detections) if detections else 0.0
        recall = matched / len(ground_truth) if ground_truth else 0.0
        f1 = 0.0 if precision + recall == 0 else 2 * precision * recall / (precision + recall)
        return {
            "matched": matched,
            "detections": len(detections),
            "ground_truth": len(ground_truth),
            "precision": round(precision, 4),
            "recall": round(recall, 4),
            "f1": round(f1, 4),
            "iou_threshold": iou_threshold,
        }
