"""VisitorCounter facade combining YOLOv8n, ByteTrack, virtual line counting, and overlay rendering."""

from __future__ import annotations

import argparse
from typing import Any

import cv2
import numpy as np

from shared.contracts import FrameStats, LineSegment, PersonDetection, Point2D

from .counter import LineCrossCounter
from .detector import PersonDetector
from .tracker import PersonTracker


class VisitorCounter:
    """Production VisitorCounterProtocol implementation for visitor-counter."""

    def __init__(
        self,
        model_path: str | None = None,
        line: LineSegment | None = None,
        conf_threshold: float | None = None,
        device: str | None = None,
    ) -> None:
        self._detector = PersonDetector(
            model_path=model_path,
            conf_threshold=conf_threshold,
            device=device,
        )
        self._tracker = PersonTracker(self._detector)
        self._counter = LineCrossCounter(
            line=line,
            dead_zone_px=12.0,
            cooldown_frames=30,
            min_track_frames=3,
            confirm_frames=4,
            ema_alpha=0.45,
        )

    @property
    def device(self) -> str:
        return self._detector.device

    @property
    def line(self) -> LineSegment | None:
        return self._counter.line

    def set_line(self, p1: Point2D, p2: Point2D) -> None:
        self._counter.set_line(p1, p2)

    def reset(self) -> None:
        self._counter.reset()
        self._tracker.reset()

    def process_frame(self, frame: np.ndarray) -> tuple[np.ndarray, dict[str, Any]]:
        if frame is None or not hasattr(frame, "shape") or len(frame.shape) < 2:
            raise ValueError("process_frame expects a valid HxW[xC] numpy.ndarray image")

        height, width = int(frame.shape[0]), int(frame.shape[1])
        line = self._counter.ensure_line(width, height)

        people = self._tracker.update(frame)
        entered, exited, current = self._counter.update(people)

        output = frame.copy()
        self._draw_overlay(output, line, people, entered, exited, current)

        stats = FrameStats(
            entered=entered,
            exited=exited,
            current=current,
            people=people,
        ).to_ml_dict()
        return output, stats

    @staticmethod
    def _draw_overlay(
        frame: np.ndarray,
        line: LineSegment,
        people: list[PersonDetection],
        entered: int,
        exited: int,
        current: int,
    ) -> None:
        p1, p2 = line
        cv2.line(frame, p1, p2, (0, 230, 255), 2, cv2.LINE_AA)
        cv2.circle(frame, p1, 4, (0, 230, 255), -1, cv2.LINE_AA)
        cv2.circle(frame, p2, 4, (0, 230, 255), -1, cv2.LINE_AA)

        # Draw clear IN / OUT side labels along the normal of p1 -> p2
        dx = float(p2[0] - p1[0])
        dy = float(p2[1] - p1[1])
        length = float((dx * dx + dy * dy) ** 0.5)
        if length > 1e-3:
            nx, ny = -dy / length, dx / length  # points to side +1 (IN)
            mid_x = (p1[0] + p2[0]) / 2.0
            mid_y = (p1[1] + p2[1]) / 2.0
            h_img, w_img = frame.shape[:2]
            in_pos = (
                int(max(10, min(w_img - 45, mid_x + nx * 24))),
                int(max(20, min(h_img - 10, mid_y + ny * 24))),
            )
            out_pos = (
                int(max(10, min(w_img - 55, mid_x - nx * 24))),
                int(max(20, min(h_img - 10, mid_y - ny * 24))),
            )
            cv2.putText(frame, "IN", in_pos, cv2.FONT_HERSHEY_SIMPLEX, 0.55, (74, 222, 128), 2, cv2.LINE_AA)
            cv2.putText(frame, "OUT", out_pos, cv2.FONT_HERSHEY_SIMPLEX, 0.55, (96, 125, 255), 2, cv2.LINE_AA)

        for person in people:
            x1, y1, x2, y2 = person.bbox
            cv2.rectangle(frame, (x1, y1), (x2, y2), (34, 197, 94), 2)
            anchor_x, anchor_y = LineCrossCounter.anchor_point(person.bbox)
            cv2.circle(frame, (int(anchor_x), int(anchor_y)), 4, (56, 189, 248), -1, cv2.LINE_AA)

            label = f"ID {person.id}"
            label_y = max(20, y1 - 8)
            cv2.putText(
                frame,
                label,
                (x1, label_y),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.55,
                (34, 197, 94),
                2,
                cv2.LINE_AA,
            )

        banner = f"IN: {entered}  OUT: {exited}  CUR: {current}"
        cv2.rectangle(frame, (10, 10), (315, 44), (15, 23, 42), -1)
        cv2.putText(
            frame,
            banner,
            (18, 33),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.65,
            (248, 250, 252),
            2,
            cv2.LINE_AA,
        )


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Standalone ML VisitorCounter runner")
    parser.add_argument("--video", required=True, help="Path to MP4/AVI video file")
    parser.add_argument("--model", default=None, help="Path to YOLO weights (default: yolov8n.pt)")
    parser.add_argument("--conf", type=float, default=None, help="Detection confidence threshold")
    parser.add_argument("--save", default=None, help="Optional output video path")
    parser.add_argument("--max-frames", type=int, default=0, help="Stop after N frames (0 = all)")
    return parser.parse_args()


def main() -> None:
    args = _parse_args()
    counter = VisitorCounter(model_path=args.model, conf_threshold=args.conf)

    cap = cv2.VideoCapture(args.video)
    if not cap.isOpened():
        raise SystemExit(f"Cannot open video: {args.video}")

    writer = None
    if args.save:
        fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        fourcc = cv2.VideoWriter_fourcc(*"mp4v")
        writer = cv2.VideoWriter(args.save, fourcc, fps, (w, h))

    frames = 0
    last_stats: dict[str, Any] = {"entered": 0, "exited": 0, "current": 0}
    try:
        while True:
            ok, frame = cap.read()
            if not ok:
                break
            processed, last_stats = counter.process_frame(frame)
            if writer is not None:
                writer.write(processed)
            frames += 1
            if args.max_frames and frames >= args.max_frames:
                break
    finally:
        cap.release()
        if writer is not None:
            writer.release()

    print(
        f"Processed {frames} frames on {counter.device}: "
        f"entered={last_stats['entered']} exited={last_stats['exited']} current={last_stats['current']}"
    )


if __name__ == "__main__":
    main()
