"""Deterministic test doubles shared by the unit and integration tests."""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass, field
from datetime import datetime, timedelta

from mtr_alarm.client import (
    HONG_KONG,
    DataUnavailableError,
    NextTrainError,
    Observation,
    TrainEntry,
)
from mtr_alarm.lines import Route
from mtr_alarm.tracking import BoardingMatch, Estimate

BASE = datetime(2026, 12, 10, 16, 0, 0, tzinfo=HONG_KONG)


def at(seconds: float) -> datetime:
    """API time ``seconds`` after the shared base time."""
    return BASE + timedelta(seconds=seconds)


def train(arrival: float, destination: str = "TUM", seq: int | None = None) -> TrainEntry:
    return TrainEntry(arrival=at(arrival), destination=destination, seq=seq)


def observation(
    route: Route, station: str, now: float, arrivals: list[float], destination: str | None = None
) -> Observation:
    dest = destination or route.terminus.code
    return Observation(
        line="TML",
        station=station,
        direction=route.direction,
        response_time=at(now),
        reference_time=at(now),
        trains=tuple(train(a, dest, i + 1) for i, a in enumerate(sorted(arrivals))),
    )


class FakeClock:
    def __init__(self, start: float = 0.0) -> None:
        self.time = start
        self.sleeps: list[float] = []

    def now(self) -> float:
        return self.time

    def sleep(self, seconds: float) -> None:
        self.sleeps.append(seconds)
        self.time += seconds


@dataclass
class Request:
    time: float
    station: str


class FakeSource:
    """Serves observations computed from a timetable of train arrival offsets.

    ``timetable`` holds one mapping per train from station code to arrival offset in seconds
    after ``BASE``. The fake clock's time is the API time. ``failures`` maps a 0-based request
    number to the exception to raise; ``mutate`` can alter the arrival offsets served.
    """

    def __init__(
        self,
        route: Route,
        clock: FakeClock,
        timetable: Sequence[Mapping[str, float]],
        failures: Mapping[int, NextTrainError] | None = None,
        mutate: Callable[[int, str, float], float] | None = None,
    ) -> None:
        self.route = route
        self.clock = clock
        self.timetable = timetable
        self.failures = dict(failures or {})
        self.mutate = mutate
        self.requests: list[Request] = []

    def fetch_observation(self, station: str, direction: str) -> Observation:
        number = len(self.requests)
        self.requests.append(Request(self.clock.now(), station))
        if number in self.failures:
            raise self.failures[number]
        now = self.clock.now()
        arrivals = []
        for schedule in self.timetable:
            if station not in schedule:
                continue
            arrival = schedule[station]
            if self.mutate is not None:
                arrival = self.mutate(number, station, arrival)
            if arrival >= now:
                arrivals.append(arrival)
        if not arrivals:
            raise DataUnavailableError("no trains")
        return observation(self.route, station, now, arrivals)


@dataclass
class RecordingOutput:
    events: list[tuple[str, object]] = field(default_factory=list)

    def tracking_started(self, route: Route, boarding: BoardingMatch) -> None:
        self.events.append(("started", boarding))

    def estimate(self, estimate: Estimate) -> None:
        self.events.append(("estimate", estimate))

    def warning(self, estimate: Estimate) -> None:
        self.events.append(("warning", estimate))

    def completed(self, estimate: Estimate) -> None:
        self.events.append(("completed", estimate))

    def stopped(self, reason: str, last_estimate: Estimate | None) -> None:
        self.events.append(("stopped", (reason, last_estimate)))

    def kinds(self) -> list[str]:
        return [kind for kind, _ in self.events]

    def stop(self) -> tuple[str, Estimate | None]:
        """The reason and stale estimate of the last ``stopped`` event."""
        for kind, payload in reversed(self.events):
            if kind == "stopped":
                assert isinstance(payload, tuple)
                reason, last = payload
                return reason, last
        raise AssertionError("journey did not stop")
