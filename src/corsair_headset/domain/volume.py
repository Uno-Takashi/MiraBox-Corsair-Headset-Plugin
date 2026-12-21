"""How a knob turn or a key press changes the volume."""

from __future__ import annotations

from .audio import LEVEL_MAX, LEVEL_MIN

STEPS = (1, 2, 5)  # percent per knob tick or key press (the `step` setting)
DEFAULT_STEP = 2


def parse_step(setting: object) -> int:
    """The `step` setting ("1", "2", "5", or a number) as a step; anything else is the default."""
    try:
        step = int(str(setting))
    except ValueError:
        return DEFAULT_STEP
    return step if step in STEPS else DEFAULT_STEP


def stepped(level: int, ticks: int, step: int) -> int:
    """The level `ticks` steps away from `level`, on multiples of `step`, clamped to 0..100.

    From 45 with a step of 5: one tick up is 50, one down is 40. From 46 with a step of 2: 48 and 44.
    """
    if ticks == 0:
        return level
    if ticks > 0:
        target = (level // step + ticks) * step
    else:
        target = (-(-level // step) + ticks) * step
    return min(max(target, LEVEL_MIN), LEVEL_MAX)
