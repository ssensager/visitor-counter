"""YOLOv8n person detector wrapper with single model load and GPU/CPU auto-selection."""

from __future__ import annotations

import logging
import os
from typing import Any

logger = logging.getLogger(__name__)

PERSON_CLASS_ID = 0
DEFAULT_MODEL_PATH = "yolov8n.pt"
DEFAULT_CONF_THRESHOLD = 0.35


def resolve_device(requested: str | None = None) -> str:
    """Select inference device: explicit arg -> DEVICE env -> CUDA if available -> CPU."""
    explicit = (requested or os.getenv("DEVICE", "")).strip()
    if explicit:
        return explicit
    try:
        import torch

        if torch.cuda.is_available():
            return "cuda:0"
    except Exception:  # noqa: BLE001
        pass
    return "cpu"


class PersonDetector:
    """Loads pretrained YOLOv8n once and runs person-only detection/tracking."""

    def __init__(
        self,
        model_path: str | None = None,
        conf_threshold: float | None = None,
        device: str | None = None,
    ) -> None:
        resolved_model = (model_path or os.getenv("MODEL_PATH") or DEFAULT_MODEL_PATH).strip()
        if conf_threshold is None:
            env_conf = os.getenv("CONF_THRESHOLD", "").strip()
            resolved_conf = float(env_conf) if env_conf else DEFAULT_CONF_THRESHOLD
        else:
            resolved_conf = float(conf_threshold)

        self.model_path = resolved_model
        self.conf_threshold = resolved_conf
        self.device = resolve_device(device)

        from ultralytics import YOLO

        logger.info(
            "Loading YOLO model '%s' on device '%s' (conf=%.2f)",
            self.model_path,
            self.device,
            self.conf_threshold,
        )
        self.model = YOLO(self.model_path)

    def track(self, frame: Any, tracker: str = "bytetrack.yaml", persist: bool = True) -> Any:
        """Run person-only tracking on a single BGR frame."""
        results = self.model.track(
            source=frame,
            persist=persist,
            classes=[PERSON_CLASS_ID],
            conf=self.conf_threshold,
            device=self.device,
            tracker=tracker,
            verbose=False,
        )
        return results[0] if results else None

    def reset_tracker(self) -> None:
        """Reset Ultralytics internal tracker state without reloading model weights."""
        predictor = getattr(self.model, "predictor", None)
        if predictor is None:
            return
        trackers = getattr(predictor, "trackers", None)
        if not trackers:
            return
        for tracker in trackers:
            if hasattr(tracker, "reset"):
                tracker.reset()
