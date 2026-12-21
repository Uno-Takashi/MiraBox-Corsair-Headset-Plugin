"""The controllers: the knob and key actions, by the last part of their manifest UUID."""

from __future__ import annotations

from collections.abc import Callable

from ....application.monitor import MonitorRegistry
from .base import HeadsetAction
from .key import KeyAction
from .knob import KnobAction

ACTIONS: dict[str, type[HeadsetAction]] = {"knob": KnobAction, "key": KeyAction}

ActionFactory = Callable[[str, str, dict, object], "HeadsetAction | None"]


def action_factory(registry: MonitorRegistry) -> ActionFactory:
    """`create_action(uuid, context, settings, plugin)` for the plugin runtime, with `registry` injected."""

    def create_action(uuid: str, context: str, settings: dict, plugin) -> HeadsetAction | None:
        cls = ACTIONS.get(uuid.rsplit(".", 1)[-1])
        return cls(uuid, context, settings, plugin, registry) if cls else None

    return create_action
