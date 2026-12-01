"""Unit tests for pure virtual-line crossing geometry in ml.counter.LineCrossCounter."""

from __future__ import annotations

from ml.counter import LineCrossCounter
from shared.contracts import PersonDetection


def _box_at(cx: int, anchor_y: int, width: int = 40, height: int = 100) -> list[int]:
    # anchor_point uses y1 + 0.85 * height => y1 = anchor_y - 0.85 * height
    y1 = int(anchor_y - 0.85 * height)
    return [cx - width // 2, y1, cx + width // 2, y1 + height]


def test_single_enter_and_exit() -> None:
    counter = LineCrossCounter(line=((0, 200), (400, 200)), dead_zone_px=5.0, cooldown_frames=5)

    # Person 1 crosses top -> bottom (entered)
    for y in (150, 180, 200, 220, 250):
        counter.update([PersonDetection(id=1, bbox=_box_at(200, y))])
    assert (counter.entered, counter.exited, counter.current) == (1, 0, 1)

    # Person 2 crosses bottom -> top (exited)
    for y in (260, 220, 200, 180, 140):
        counter.update([PersonDetection(id=2, bbox=_box_at(100, y))])
    assert (counter.entered, counter.exited, counter.current) == (1, 1, 0)


def test_dead_zone_prevents_jitter_double_count() -> None:
    counter = LineCrossCounter(line=((0, 200), (400, 200)), dead_zone_px=8.0, cooldown_frames=10)

    # Oscillating near the line inside dead zone should not produce crossings
    for y in (180, 196, 203, 197, 204, 195, 202, 185):
        counter.update([PersonDetection(id=7, bbox=_box_at(200, y))])
    assert (counter.entered, counter.exited, counter.current) == (0, 0, 0)


def test_cooldown_prevents_rapid_bounce() -> None:
    counter = LineCrossCounter(line=((0, 200), (400, 200)), dead_zone_px=4.0, cooldown_frames=10)

    # First real crossing counts
    counter.update([PersonDetection(id=3, bbox=_box_at(150, 170))])
    counter.update([PersonDetection(id=3, bbox=_box_at(150, 230))])
    assert (counter.entered, counter.exited) == (1, 0)

    # Immediate bounce back within cooldown should be ignored
    counter.update([PersonDetection(id=3, bbox=_box_at(150, 170))])
    assert (counter.entered, counter.exited) == (1, 0)


def test_outside_short_segment_is_ignored() -> None:
    counter = LineCrossCounter(line=((100, 200), (200, 200)), dead_zone_px=4.0, cooldown_frames=2)

    counter.update([PersonDetection(id=5, bbox=_box_at(350, 150))])
    counter.update([PersonDetection(id=5, bbox=_box_at(350, 250))])
    assert (counter.entered, counter.exited, counter.current) == (0, 0, 0)


def test_reset_clears_state() -> None:
    counter = LineCrossCounter(line=((0, 200), (400, 200)))
    counter.update([PersonDetection(id=1, bbox=_box_at(200, 150))])
    counter.update([PersonDetection(id=1, bbox=_box_at(200, 250))])
    assert counter.entered == 1

    counter.reset()
    assert (counter.entered, counter.exited, counter.current) == (0, 0, 0)


def test_brief_crouch_spike_is_ignored_by_confirm_frames() -> None:
    counter = LineCrossCounter(
        line=((0, 200), (400, 200)),
        dead_zone_px=10.0,
        cooldown_frames=10,
        confirm_frames=4,
        ema_alpha=0.5,
    )
    # Person stands above line (inside)
    for _ in range(5):
        counter.update([PersonDetection(id=9, bbox=_box_at(200, 170))])
    # Brief 2-frame dip below line (crouching to inspect shelf) then back up
    counter.update([PersonDetection(id=9, bbox=_box_at(200, 225))])
    counter.update([PersonDetection(id=9, bbox=_box_at(200, 225))])
    for _ in range(5):
        counter.update([PersonDetection(id=9, bbox=_box_at(200, 175))])
    assert (counter.entered, counter.exited, counter.current) == (0, 0, 0)
