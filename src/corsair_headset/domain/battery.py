"""The battery of a wireless headset, as its receiver (or the headset on its cable) reports it."""

from __future__ import annotations

from dataclasses import dataclass

from .bragi import CHARGING, DISCHARGING, FULL, LEVEL_MAX

CHARGE_STATES = {0: "not charging", CHARGING: "charging", DISCHARGING: "discharging", FULL: "full"}


@dataclass(frozen=True)
class Battery:
    """One reading. `connected=False`: the receiver is there, but the headset is off, asleep or out of range."""

    connected: bool
    level: int | None = None  # tenths of a percent, 0..1000; None when the headset did not answer
    charge_state: int | None = None  # CHARGING / DISCHARGING / FULL / 0; None when unknown

    @property
    def percent(self) -> int | None:
        """The battery in whole percent (None when unknown)."""
        return None if self.level is None or not self.connected else min(self.level, LEVEL_MAX) // 10

    @property
    def charging(self) -> bool:
        return self.connected and self.charge_state == CHARGING

    @property
    def full(self) -> bool:
        return self.connected and self.charge_state == FULL

    @property
    def on_power(self) -> bool:
        """Charging, or full and still on the cable: the pictures show a bolt."""
        return self.charging or self.full

    @property
    def charge_text(self) -> str:
        """For people: "charging", "discharging", "full", "not charging", "unknown", "off"."""
        if not self.connected:
            return "off"
        if self.charge_state is None:
            return "unknown"
        return CHARGE_STATES.get(self.charge_state, f"state {self.charge_state}")


OFF = Battery(connected=False)
