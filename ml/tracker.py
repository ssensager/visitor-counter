"""ByteTrack persistent person tracking adapter over PersonDetector."""

from __future__ import annotations

from typing import Any

from shared.contracts import PersonDetection

from .detector import PersonDetector


class PersonTracker:
    """Tracks people across frames using Ultralytics ByteTrack and returns PersonDetection list."""

    def __init__(
        self,
        detector: PersonDetector,
        tracker_config: str = "bytetrack.yaml",
    ) -> None:
        self._detector = detector
        self._tracker_config = tracker_config

    def update(self, frame: Any) -> list[PersonDetection]:
        """Run one tracking step and extract integer IDs and [x1, y1, x2, y2] bboxes."""
        result = self._detector.track(
            frame=frame,
            tracker=self._tracker_config,
            persist=True,
        )
        if result is None or result.boxes is None or len(result.boxes) == 0:
            return []

        boxes = result.boxes
        xyxy_list = boxes.xyxy.cpu().tolist()
        ids_tensor = boxes.id
        ids_list = ids_tensor.int().cpu().tolist() if ids_tensor is not None else None

        detections: list[PersonDetection] = []
        for idx, coords in enumerate(xyxy_list):
            if ids_list is None:
                # Without a persistent tracker ID we skip counting-unreliable boxes
                continue
            track_id = int(ids_list[idx])
            x1, y1, x2, y2 = (int(round(v)) for v in coords[:4])
            detections.append(PersonDetection(id=track_id, bbox=[x1, y1, x2, y2]))
        return detections

    def reset(self) -> None:
        """Clear ByteTrack state for a fresh video without reloading weights."""
        self._detector.reset_tracker()
