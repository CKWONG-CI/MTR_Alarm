"""Journey controller: orchestrates validation, boarding, polling, warning and completion."""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from enum import Enum
from typing import Protocol

from .alerts import ArrivalMonitor
from .client import (
    DataUnavailableError,
    HttpError,
    MalformedResponseError,
    NetworkError,
    NextTrainError,
    Observation,
    RequestTimeoutError,
    ServiceAlertError,
    TrainEntry,
)
from .lines import Route
from .tracking import (
    BoardingMatch,
    Estimate,
    MatchingConfig,
    NoMatch,
    Tracker,
    next_suitable_train,
)

# One routine request per cycle; the exceptional destination refetch is outside this cadence.
ROUTINE_CYCLE_SECONDS = 30.0


class JourneyState(Enum):
    PRE_BOARDING = "pre-boarding"
    ACTIVE = "active"
    WAITING_FOR_ARRIVAL = "waiting for estimated arrival"
    STOPPED = "stopped"
    COMPLETED = "completed"


class Clock(Protocol):
    def now(self) -> float: ...

    def sleep(self, seconds: float) -> None: ...


class ObservationSource(Protocol):
    def fetch_observation(self, station: str, direction: str) -> Observation: ...


class JourneyOutput(Protocol):
    def tracking_started(self, route: Route, boarding: BoardingMatch) -> None: ...

    def estimate(self, estimate: Estimate) -> None: ...

    def warning(self, estimate: Estimate) -> None: ...

    def completed(self, estimate: Estimate) -> None: ...

    def stopped(self, reason: str, last_estimate: Estimate | None) -> None: ...


@dataclass(frozen=True)
class PreBoarding:
    route: Route
    train: TrainEntry
    reference_time: datetime


class JourneyUnavailableError(Exception):
    """Live data is unavailable before boarding, so the journey cannot start."""


def failure_message(error: NextTrainError) -> str:
    if isinstance(error, RequestTimeoutError):
        return "The request to the MTR Next Train service timed out."
    if isinstance(error, NetworkError):
        return "The MTR Next Train service could not be reached."
    if isinstance(error, HttpError):
        return f"The MTR Next Train service returned an error (HTTP {error.status_code})."
    if isinstance(error, ServiceAlertError):
        return f"MTR reports a service alert: {error.message}"
    if isinstance(error, MalformedResponseError):
        return "The MTR Next Train service returned data that could not be validated."
    if isinstance(error, DataUnavailableError):
        return "No usable live train data is available."
    return "Live train data could not be obtained."


class JourneyController:
    def __init__(
        self,
        route: Route,
        source: ObservationSource,
        clock: Clock,
        output: JourneyOutput,
        matching: MatchingConfig | None = None,
    ) -> None:
        self.route = route
        self.state = JourneyState.PRE_BOARDING
        self.last_estimate: Estimate | None = None
        self.monitor = ArrivalMonitor()
        self._source = source
        self._clock = clock
        self._output = output
        self._tracker = Tracker(route, matching)
        self._expected: TrainEntry | None = None
        self._next_routine = 0.0

    @property
    def warning_issued(self) -> bool:
        return self.monitor.warning_issued

    def prepare(self) -> PreBoarding:
        """Request the start-station estimate. Raises ``JourneyUnavailableError`` if the
        journey cannot start; no tracking or timetable fallback is attempted."""
        try:
            observation = self._source.fetch_observation(
                self.route.start.code, self.route.direction
            )
        except NextTrainError as exc:
            self.state = JourneyState.STOPPED
            raise JourneyUnavailableError(failure_message(exc)) from exc
        train = next_suitable_train(self.route, observation)
        if train is None:
            self.state = JourneyState.STOPPED
            raise JourneyUnavailableError(
                "No train serving your destination is listed at the start station."
            )
        self._expected = train
        return PreBoarding(self.route, train, observation.reference_time)

    def confirm_boarding(self) -> bool:
        """Start tracking after the passenger confirms boarding. Returns False if it stopped."""
        if self.state is not JourneyState.PRE_BOARDING or self._expected is None:
            raise RuntimeError("prepare() must succeed before confirming boarding")
        started = self._clock.now()
        try:
            observation = self._source.fetch_observation(
                self.route.start.code, self.route.direction
            )
        except NextTrainError as exc:
            self._stop(failure_message(exc))
            return False
        result = self._tracker.start(self._expected.arrival, observation, self._clock.now())
        if isinstance(result, NoMatch):
            self._stop(result.reason)
            return False
        self.state = JourneyState.ACTIVE
        self._next_routine = started + ROUTINE_CYCLE_SECONDS
        self._output.tracking_started(self.route, result)
        return True

    def run(self) -> None:
        """Run until the journey is completed or stopped."""
        while self.state in (JourneyState.ACTIVE, JourneyState.WAITING_FOR_ARRIVAL):
            self._step()

    def _step(self) -> None:
        events: list[tuple[float, int, str]] = [(self._next_routine, 2, "routine")]
        if self.monitor.completion_at is not None:
            events.append((self.monitor.completion_at, 0, "completion"))
        if self.monitor.refetch_at is not None:
            events.append((self.monitor.refetch_at, 1, "refetch"))
        due, _, kind = min(events)

        delay = due - self._clock.now()
        if delay > 0:
            self._clock.sleep(delay)

        if kind == "completion":
            self._complete()
        elif kind == "refetch":
            self._refetch()
        else:
            self._routine()

    def _routine(self) -> None:
        started = self._clock.now()
        self._next_routine = started + ROUTINE_CYCLE_SECONDS
        station = self._tracker.station_to_query(started)
        estimate = self._request(station.code)
        if estimate is None:
            return
        self._output.estimate(estimate)
        if self.monitor.on_routine(estimate):
            self._output.warning(estimate)
        refetch_at = self.monitor.refetch_at
        if refetch_at is not None and refetch_at <= self._clock.now():
            self._refetch()

    def _refetch(self) -> None:
        estimate = self._request(self.route.destination.code)
        if estimate is None:
            return
        self._output.estimate(estimate)
        if self.monitor.on_refetch(estimate):
            self._output.warning(estimate)
        self.state = JourneyState.WAITING_FOR_ARRIVAL

    def _request(self, station_code: str) -> Estimate | None:
        try:
            observation = self._source.fetch_observation(station_code, self.route.direction)
        except NextTrainError as exc:
            self._stop(failure_message(exc))
            return None
        result = self._tracker.update(observation, self._clock.now())
        if isinstance(result, NoMatch):
            self._stop(result.reason)
            return None
        self.last_estimate = result
        return result

    def _complete(self) -> None:
        assert self.last_estimate is not None
        self.monitor.refetch_at = None
        self.monitor.completion_at = None
        self.state = JourneyState.COMPLETED
        self._output.completed(self.last_estimate)

    def _stop(self, reason: str) -> None:
        self.monitor.cancel()
        self.state = JourneyState.STOPPED
        self._output.stopped(reason, self.last_estimate)
