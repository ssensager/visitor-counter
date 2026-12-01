"""Virtual line crossing counter with dead-zone hysteresis and anti-bounce cooldown."""

from __future__ import annotations

import math
from dataclasses import dataclass

from shared.contracts import LineSegment, PersonDetection, Point2D


@dataclass
class _TrackMemory:
    last_side: int  # confirmed side: -1 or +1
    ema_x: float
    ema_y: float
    seen_frames: int = 1
    pending_side: int = 0
    pending_streak: int = 0
    last_cross_frame: int = -10_000


class LineCrossCounter:
    """Counts directional crossings over a 2D line segment with EMA smoothing and debounce."""

    def __init__(
        self,
        line: LineSegment | None = None,
        dead_zone_px: float = 8.0,
        cooldown_frames: int = 20,
        segment_margin: float = 0.05,
        min_track_frames: int = 2,
        confirm_frames: int = 1,
        ema_alpha: float = 1.0,
    ) -> None:
        self._line: LineSegment | None = self._normalize_line(line) if line is not None else None
        self._dead_zone_px = float(dead_zone_px)
        self._cooldown_frames = int(cooldown_frames)
        self._segment_margin = float(segment_margin)
        self._min_track_frames = max(1, int(min_track_frames))
        self._confirm_frames = max(1, int(confirm_frames))
        self._ema_alpha = max(0.05, min(1.0, float(ema_alpha)))

        self._entered = 0
        self._exited = 0
        self._frame_index = 0
        self._tracks: dict[int, _TrackMemory] = {}

    @staticmethod
    def _normalize_line(line: LineSegment) -> LineSegment:
        (x1, y1), (x2, y2) = line
        return ((int(x1), int(y1)), (int(x2), int(y2)))

    @property
    def line(self) -> LineSegment | None:
        return self._line

    @property
    def entered(self) -> int:
        return self._entered

    @property
    def exited(self) -> int:
        return self._exited

    @property
    def current(self) -> int:
        return self._entered - self._exited

    def set_line(self, p1: Point2D, p2: Point2D) -> None:
        self._line = self._normalize_line((p1, p2))
        self._tracks.clear()

    def ensure_line(self, width: int, height: int) -> LineSegment:
        if self._line is None:
            mid_y = int(height) // 2
            self._line = ((0, mid_y), (int(width), mid_y))
        return self._line

    def reset(self) -> None:
        self._entered = 0
        self._exited = 0
        self._frame_index = 0
        self._tracks.clear()

    @staticmethod
    def anchor_point(bbox: list[int]) -> tuple[float, float]:
        """Lower-body center (75% height) — stabler than bottom edge when crouching or near frame border."""
        x1, y1, x2, y2 = bbox
        return ((x1 + x2) / 2.0, y1 + 0.75 * (y2 - y1))

    def _classify_point(self, px: float, py: float) -> tuple[int, bool]:
        """Return (side in {-1, 0, +1}, within_segment_projection)."""
        assert self._line is not None
        (x1, y1), (x2, y2) = self._line
        dx = float(x2 - x1)
        dy = float(y2 - y1)
        length = math.hypot(dx, dy)
        if length < 1e-6:
            return 0, False

        # Cross product gives signed perpendicular distance * length.
        # For a standard horizontal line left->right ((0, H/2) -> (W, H/2)),
        # moving top->bottom changes cross from negative (-1) to positive (+1) => entered.
        cross = dx * (py - y1) - dy * (px - x1)
        signed_dist = cross / length

        # Projection parameter t along segment [0, 1].
        t = ((px - x1) * dx + (py - y1) * dy) / (length * length)
        within_segment = -self._segment_margin <= t <= (1.0 + self._segment_margin)

        if abs(signed_dist) < self._dead_zone_px:
            return 0, within_segment
        return (1 if signed_dist > 0 else -1), within_segment

    def update(self, detections: list[PersonDetection]) -> tuple[int, int, int]:
        """Update track states for current frame and return (entered, exited, current)."""
        self._frame_index += 1
        if self._line is None:
            return self._entered, self._exited, self.current

        for person in detections:
            raw_x, raw_y = self.anchor_point(person.bbox)
            memory = self._tracks.get(person.id)

            if memory is None:
                side, _within = self._classify_point(raw_x, raw_y)
                if side == 0:
                    continue
                self._tracks[person.id] = _TrackMemory(
                    last_side=side,
                    ema_x=raw_x,
                    ema_y=raw_y,
                    seen_frames=1,
                )
                continue

            # Exponential moving average damps crouch/occlusion bbox jumps
            a = self._ema_alpha
            memory.ema_x = a * raw_x + (1.0 - a) * memory.ema_x
            memory.ema_y = a * raw_y + (1.0 - a) * memory.ema_y
            memory.seen_frames += 1

            side, within_segment = self._classify_point(memory.ema_x, memory.ema_y)
            if side == 0:
                memory.pending_side = 0
                memory.pending_streak = 0
                continue

            if side == memory.last_side:
                memory.pending_side = 0
                memory.pending_streak = 0
                continue

            # Require consecutive frames on the new side before confirming a crossing
            if side == memory.pending_side:
                memory.pending_streak += 1
            else:
                memory.pending_side = side
                memory.pending_streak = 1

            if memory.pending_streak >= self._confirm_frames:
                if (
                    within_segment
                    and memory.seen_frames >= self._min_track_frames
                    and (self._frame_index - memory.last_cross_frame) >= self._cooldown_frames
                ):
                    if memory.last_side < 0 and side > 0:
                        self._entered += 1
                    else:
                        self._exited += 1
                    memory.last_cross_frame = self._frame_index
                memory.last_side = side
                memory.pending_side = 0
                memory.pending_streak = 0

        return self._entered, self._exited, self.current
