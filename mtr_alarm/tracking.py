"""Estimate and matching: infer a plausible train, its next station and uncertainty.

Station-level data carries no train identity and no inter-station times, so the tracker
only uses ordering and ETA proximity (see doc/detailed-design.md, section 3).
"""

from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta

from .client import Observation, TrainEntry
from .lines import Route, Station


@dataclass(frozen=True)
class MatchingConfig:
    # How far an ETA may move between refreshes and still be the same train.
    match_tolerance: timedelta = timedelta(seconds=90)
    # Sanity bounds on a train's arrival at the next station relative to its arrival at the
    # previous one. They only exclude implausible entries; they are not travel-time estimates.
    min_hop: timedelta = timedelta(seconds=60)
    max_hop: timedelta = timedelta(seconds=480)


@dataclass(frozen=True)
class Estimate:
    """An estimated position. The train identity and physical location are inferred."""

    previous_station: Station
    next_station: Station
    arrival: datetime
    reference_time: datetime
    received_at: float
    is_destination: bool
    uncertain: bool = False
    uncertainty_reason: str | None = None

    @property
    def remaining(self) -> timedelta:
        return max(self.arrival - self.reference_time, timedelta(0))

    @property
    def arrival_local(self) -> float:
        """Estimated arrival on the injected local clock."""
        return self.received_at + self.remaining.total_seconds()


@dataclass(frozen=True)
class NoMatch:
    reason: str


@dataclass(frozen=True)
class BoardingMatch:
    arrival: datetime
    uncertain: bool = False
    uncertainty_reason: str | None = None


def suitable_trains(route: Route, observation: Observation) -> list[TrainEntry]:
    return [t for t in observation.trains if route.train_reaches_destination(t.destination)]


def next_suitable_train(route: Route, observation: Observation) -> TrainEntry | None:
    trains = suitable_trains(route, observation)
    return trains[0] if trains else None


@dataclass(frozen=True)
class _Known:
    index: int
    arrival: datetime


class Tracker:
    def __init__(self, route: Route, config: MatchingConfig | None = None) -> None:
        self._route = route
        self._config = config or MatchingConfig()
        self._last: _Known | None = None
        self._matched: _Known | None = None
        self._hop_uncertainty: str | None = None
        self._reference: datetime | None = None
        self._received_at = 0.0

    def start(
        self,
        expected_arrival: datetime,
        observation: Observation,
        received_at: float,
    ) -> BoardingMatch | NoMatch:
        """Choose the boarded train from a fresh observation at the start station.

        ``expected_arrival`` is the arrival of the next suitable train shown before boarding.
        """
        cfg = self._config
        trains = suitable_trains(self._route, observation)
        near = [t for t in trains if abs(t.arrival - expected_arrival) <= cfg.match_tolerance]
        result: BoardingMatch | NoMatch
        if near:
            chosen = min(near, key=lambda t: (abs(t.arrival - expected_arrival), t.arrival))
            if len(near) > 1:
                result = BoardingMatch(
                    chosen.arrival,
                    True,
                    "More than one train was due at your boarding time.",
                )
            else:
                result = BoardingMatch(chosen.arrival)
        elif expected_arrival <= observation.reference_time:
            # The train shown before boarding has already arrived and left the list.
            result = BoardingMatch(expected_arrival)
        else:
            arriving = [
                t for t in trains if t.arrival - observation.reference_time <= cfg.match_tolerance
            ]
            if not arriving:
                return NoMatch("No train matching your boarding was found at the start station.")
            result = BoardingMatch(
                arriving[0].arrival,
                True,
                "The train due at your boarding time differs from the one shown earlier.",
            )

        self._last = _Known(0, result.arrival)
        self._matched = None
        self._hop_uncertainty = result.uncertainty_reason
        self._remember(observation, received_at)
        return result

    def station_to_query(self, now: float) -> Station:
        """The single station to request in the next routine cycle."""
        index = self._target_index(now)
        return self._route.stations[index]

    def update(self, observation: Observation, received_at: float) -> Estimate | NoMatch:
        """Match a fresh observation of the station returned by ``station_to_query``."""
        if self._last is None:
            raise RuntimeError("start() must succeed before update()")
        index = self._route.index_of(observation.station)
        trains = suitable_trains(self._route, observation)

        if self._matched is not None and index == self._matched.index:
            outcome = self._refresh(trains)
        else:
            if self._matched is not None:
                if self._matched.arrival > self._api_now(received_at):
                    raise ValueError(f"Unexpected observation of {observation.station}")
                self._last, self._matched = self._matched, None
            if index != min(self._last.index + 1, len(self._route.stations) - 1):
                raise ValueError(f"Unexpected observation of {observation.station}")
            outcome = self._advance(index, trains)

        if isinstance(outcome, NoMatch):
            return outcome
        entry, uncertainty = outcome
        self._matched = _Known(index, entry.arrival)
        self._remember(observation, received_at)
        return Estimate(
            previous_station=self._route.stations[index - 1],
            next_station=self._route.stations[index],
            arrival=entry.arrival,
            reference_time=observation.reference_time,
            received_at=received_at,
            is_destination=index == len(self._route.stations) - 1,
            uncertain=uncertainty is not None,
            uncertainty_reason=uncertainty,
        )

    def _remember(self, observation: Observation, received_at: float) -> None:
        self._reference = observation.reference_time
        self._received_at = received_at

    def _api_now(self, now: float) -> datetime:
        assert self._reference is not None
        return self._reference + timedelta(seconds=now - self._received_at)

    def _target_index(self, now: float) -> int:
        assert self._last is not None
        last_index = len(self._route.stations) - 1
        if self._matched is not None:
            if self._matched.arrival > self._api_now(now):
                return self._matched.index
            return min(self._matched.index + 1, last_index)
        return min(self._last.index + 1, last_index)

    def _refresh(self, trains: list[TrainEntry]) -> tuple[TrainEntry, str | None] | NoMatch:
        assert self._matched is not None
        predicted = self._matched.arrival
        near = [t for t in trains if abs(t.arrival - predicted) <= self._config.match_tolerance]
        if not near:
            return NoMatch("No train close to the earlier estimate is listed any more.")
        chosen = min(near, key=lambda t: (abs(t.arrival - predicted), t.arrival))
        uncertainty = self._hop_uncertainty
        if len(near) > 1:
            uncertainty = uncertainty or "More than one train has a similar arrival estimate."
        return chosen, uncertainty

    def _advance(
        self, index: int, trains: list[TrainEntry]
    ) -> tuple[TrainEntry, str | None] | NoMatch:
        assert self._last is not None
        if self._last.index >= len(self._route.stations) - 1:
            return NoMatch("The train is estimated to have passed your destination.")
        cfg = self._config
        earliest = self._last.arrival + cfg.min_hop
        latest = self._last.arrival + cfg.max_hop
        plausible = [t for t in trains if earliest <= t.arrival <= latest]
        if not plausible:
            station = self._route.stations[index].name
            return NoMatch(f"No train at {station} plausibly follows the earlier estimate.")
        self._hop_uncertainty = (
            "Several trains could be yours; following the earliest plausible one."
            if len(plausible) > 1
            else None
        )
        return plausible[0], self._hop_uncertainty
