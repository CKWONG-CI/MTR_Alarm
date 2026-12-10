"""Application wiring."""

from __future__ import annotations

import time

from .client import NextTrainClient
from .journey import (
    Clock,
    JourneyController,
    JourneyState,
    JourneyUnavailableError,
    ObservationSource,
)
from .terminal import Terminal


class SystemClock:
    def now(self) -> float:
        return time.monotonic()

    def sleep(self, seconds: float) -> None:
        time.sleep(seconds)


def run_app(terminal: Terminal, source: ObservationSource, clock: Clock) -> int:
    """Run one journey. Returns 0 if it completed, 1 otherwise."""
    route = terminal.prompt_route()
    if route is None:
        return 1
    controller = JourneyController(route, source, clock, terminal)
    try:
        pre_boarding = controller.prepare()
    except JourneyUnavailableError as exc:
        terminal.show_unavailable(str(exc))
        return 1
    terminal.show_pre_boarding(pre_boarding)
    if not terminal.confirm_boarding() or not controller.confirm_boarding():
        return 1
    controller.run()
    return 0 if controller.state is JourneyState.COMPLETED else 1


def main() -> int:
    terminal = Terminal()
    try:
        return run_app(terminal, NextTrainClient("TML"), SystemClock())
    except KeyboardInterrupt:
        print("\nTracking stopped by the user. No further warnings will be given.")
        return 1
