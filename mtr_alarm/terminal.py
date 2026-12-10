"""Terminal interaction with injectable input and output."""

from __future__ import annotations

from collections.abc import Callable
from datetime import datetime

from .journey import PreBoarding
from .lines import Route, RouteError, build_route
from .tracking import BoardingMatch, Estimate

OFFICIAL_INFO = "Please use station signage or official MTR information (www.mtr.com.hk)."


def _clock(value: datetime) -> str:
    return value.strftime("%H:%M:%S")


class Terminal:
    def __init__(
        self,
        input_fn: Callable[[str], str] = input,
        output_fn: Callable[[str], None] = print,
    ) -> None:
        self._input = input_fn
        self._print = output_fn

    def prompt_route(self) -> Route | None:
        """Ask for stations until a valid direct journey is entered; None if input ends."""
        self._print("MTR Arrival Alarm - Tuen Ma Line (TML), direct journeys only.")
        try:
            while True:
                start = self._input("Start station code (e.g. TAW): ")
                destination = self._input("Destination station code (e.g. HUH): ")
                try:
                    return build_route(start, destination)
                except RouteError as exc:
                    self._print(f"Cannot use that journey: {exc} Please try again.")
        except EOFError:
            return None

    def show_pre_boarding(self, info: PreBoarding) -> None:
        route = info.route
        self._print(
            f"Route: {route.start.name} ({route.start.code}) to "
            f"{route.destination.name} ({route.destination.code}) on the {route.line.name}, "
            f"towards {route.terminus.name}, {len(route.stations) - 1} stops."
        )
        minutes = max((info.train.arrival - info.reference_time).total_seconds(), 0) / 60
        self._print(
            f"Next suitable train at {route.start.name}: expected at "
            f"{_clock(info.train.arrival)} (about {minutes:.0f} min from now)."
        )
        self._print(
            "Note: the train you board is inferred from MTR station-level estimates. It cannot "
            "be identified with certainty, and your actual location is not tracked."
        )

    def confirm_boarding(self) -> bool:
        """Wait for a plain Enter; False if input ends."""
        prompt = "Press Enter once you are on the train to start tracking: "
        try:
            while self._input(prompt).strip():
                self._print("Please press Enter only, without typing anything.")
        except EOFError:
            return False
        return True

    def show_unavailable(self, reason: str) -> None:
        self._print(
            f"Live data is unavailable, so the journey cannot start: {reason} "
            f"No timetable fallback is offered. {OFFICIAL_INFO}"
        )

    def tracking_started(self, route: Route, boarding: BoardingMatch) -> None:
        self._print(
            "Boarding confirmed. Tracking an inferred train; the first estimate follows in "
            "about 30 seconds."
        )
        if boarding.uncertain:
            self._print(f"UNCERTAIN: {boarding.uncertainty_reason}")

    def estimate(self, estimate: Estimate) -> None:
        self._print(
            f"Estimated location: between {estimate.previous_station.name} and "
            f"{estimate.next_station.name}."
        )
        if estimate.is_destination:
            self._print(f"Next station: {estimate.next_station.name} (your destination).")
        else:
            self._print(
                f"Next station: {estimate.next_station.name}, estimated arrival "
                f"{_clock(estimate.arrival)}."
            )
        self._print(f"Last refreshed: {_clock(estimate.reference_time)} (Hong Kong time).")
        if estimate.uncertain:
            self._print(
                f"UNCERTAIN: {estimate.uncertainty_reason} This estimate may not be your train."
            )

    def warning(self, estimate: Estimate) -> None:
        name = estimate.next_station.name
        self._print("*" * 60)
        self._print(f"*** PREPARE TO GET OFF: next station {name} is your destination ***")
        self._print("*** Estimated arrival in less than 2 minutes (an estimate only). ***")
        self._print("*" * 60)

    def completed(self, estimate: Estimate) -> None:
        self._print(
            f"Estimated arrival at {estimate.next_station.name}. This is an estimate from MTR "
            "data, not a confirmation of your physical location. Tracking has ended."
        )

    def stopped(self, reason: str, last_estimate: Estimate | None) -> None:
        self._print(f"TRACKING STOPPED: {reason}")
        if last_estimate is not None:
            self._print(
                "STALE last estimate (do not rely on it): between "
                f"{last_estimate.previous_station.name} and {last_estimate.next_station.name}."
            )
        self._print(f"No arrival warning will be given. {OFFICIAL_INFO}")
        self._print("Tracking will not resume automatically; start a new journey to try again.")
