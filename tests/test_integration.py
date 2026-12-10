"""End-to-end tests of ``run_app`` with scripted input, a fake clock and a timetable-driven API.

The fake clock reads as seconds after ``BASE``, so a clock value of 900 is also the API time
``BASE + 900 s`` (16:15:00). The boarded train (``k = 0``) reaches the start station at
``boarded_at_start`` and then each next station ``hop`` seconds later; one train runs ahead of
it and one behind it, ``headway`` seconds apart.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

import mtr_alarm.app as app_module
import pytest
from mtr_alarm.app import run_app
from mtr_alarm.client import (
    DataUnavailableError,
    HttpError,
    MalformedResponseError,
    NetworkError,
    NextTrainError,
    Observation,
    RequestTimeoutError,
    ServiceAlertError,
)
from mtr_alarm.journey import JourneyController, JourneyState
from mtr_alarm.lines import Route, build_route
from mtr_alarm.terminal import Terminal

from tests.helpers import FakeClock, FakeSource, Request

Mutator = Callable[[int, str, float], float]
MutatorFactory = Callable[[FakeClock], Mutator]

TAW_HUH = build_route("TAW", "HUH")
HUH_TAW = build_route("HUH", "TAW")
STOP_ERRORS: list[tuple[NextTrainError, str]] = [
    (NetworkError("down"), "could not be reached"),
    (RequestTimeoutError("slow"), "timed out"),
    (HttpError(500), "HTTP 500"),
    (ServiceAlertError("Special train service"), "service alert"),
    (MalformedResponseError("bad"), "could not be validated"),
    (DataUnavailableError("none"), "No usable live train data"),
]


def timetable(
    route: Route,
    boarded_at_start: float = 60.0,
    *,
    hop: float = 120.0,
    headway: float = 180.0,
    last_arrival: float | None = None,
) -> list[Mapping[str, float]]:
    """Arrival offsets at every route station for the train ahead, the boarded train, the next."""
    trains: list[Mapping[str, float]] = []
    for k in (-1, 0, 1):
        first = boarded_at_start + k * headway
        schedule = {s.code: first + i * hop for i, s in enumerate(route.stations)}
        if last_arrival is not None:
            schedule[route.destination.code] = last_arrival + k * headway
        trains.append(schedule)
    return trains


def shift(changes: Mapping[float, float], station: str | None = None) -> MutatorFactory:
    """Delay every train (at ``station``, if given) by the value of the latest change at or
    before the current clock time."""

    def factory(clock: FakeClock) -> Mutator:
        def mutate(number: int, code: str, arrival: float) -> float:
            if station is not None and code != station:
                return arrival
            due = [t for t in changes if t <= clock.now()]
            return arrival + (changes[max(due)] if due else 0.0)

        return mutate

    return factory


@dataclass(frozen=True)
class Line:
    time: float
    text: str
    requests: int


@dataclass(frozen=True)
class Prompt:
    text: str
    time: float
    requests: int
    lines: int


class RecordingSource(FakeSource):
    def __init__(
        self,
        route: Route,
        clock: FakeClock,
        trains: list[Mapping[str, float]],
        failures: Mapping[int, NextTrainError] | None = None,
        mutate: Mutator | None = None,
    ) -> None:
        super().__init__(route, clock, trains, failures, mutate)
        self.directions: list[str] = []

    def fetch_observation(self, station: str, direction: str) -> Observation:
        self.directions.append(direction)
        return super().fetch_observation(station, direction)


@dataclass
class Result:
    exit_code: int
    lines: list[Line]
    prompts: list[Prompt]
    source: RecordingSource
    clock: FakeClock
    controller: JourneyController

    @property
    def requests(self) -> list[Request]:
        return self.source.requests

    @property
    def text(self) -> str:
        return "\n".join(line.text for line in self.lines)

    def lines_with(self, fragment: str) -> list[Line]:
        return [line for line in self.lines if fragment in line.text]

    def text_before(self, fragment: str) -> str:
        found: list[str] = []
        for line in self.lines:
            if fragment in line.text:
                break
            found.append(line.text)
        return "\n".join(found)

    def request_index(self, time: float, station: str | None = None, nth: int = 0) -> int:
        matches = [
            i
            for i, r in enumerate(self.requests)
            if r.time == time and (station is None or r.station == station)
        ]
        return matches[nth]


def run_journey(
    monkeypatch: pytest.MonkeyPatch,
    route: Route,
    *,
    trains: list[Mapping[str, float]] | None = None,
    inputs: Sequence[str] | None = None,
    enter_delay: float = 0.0,
    failures: Mapping[int, NextTrainError] | None = None,
    mutate: MutatorFactory | None = None,
) -> Result:
    clock = FakeClock()
    source = RecordingSource(
        route,
        clock,
        trains if trains is not None else timetable(route),
        failures,
        mutate(clock) if mutate else None,
    )
    answers = iter(inputs if inputs is not None else [route.start.code, route.destination.code, ""])
    lines: list[Line] = []
    prompts: list[Prompt] = []
    controllers: list[JourneyController] = []

    def read(prompt: str) -> str:
        prompts.append(Prompt(prompt, clock.now(), len(source.requests), len(lines)))
        if prompt.startswith("Press Enter"):
            clock.time += enter_delay
        try:
            return next(answers)
        except StopIteration:
            raise EOFError from None

    def write(text: str) -> None:
        lines.append(Line(clock.now(), text, len(source.requests)))

    class Capturing(JourneyController):
        def __init__(self, *args: Any, **kwargs: Any) -> None:
            super().__init__(*args, **kwargs)
            controllers.append(self)

    monkeypatch.setattr(app_module, "JourneyController", Capturing)
    exit_code = run_app(Terminal(read, write), source, clock)
    controller = controllers[0]
    return Result(exit_code, lines, prompts, source, clock, controller)


def assert_stopped(result: Result, stop_time: float, stop_request: int) -> None:
    """The journey stopped at the failing request and nothing happened afterwards."""
    assert result.exit_code == 1
    assert "TRACKING STOPPED" in result.text
    assert "official MTR information" in result.text
    assert "Tracking will not resume automatically" in result.text
    assert "Estimated arrival at" not in result.text
    assert result.controller.state is JourneyState.STOPPED
    assert result.controller.monitor.refetch_at is None
    assert result.controller.monitor.completion_at is None
    assert len(result.requests) == stop_request + 1
    assert result.requests[-1].time == stop_time
    assert result.clock.now() == stop_time
    stopped_at = next(i for i, line in enumerate(result.lines) if "TRACKING STOPPED" in line.text)
    assert all("PREPARE TO GET OFF" not in line.text for line in result.lines[stopped_at:])
    assert all(line.requests == stop_request + 1 for line in result.lines[stopped_at:])


def routine_requests(result: Result, refetch_times: Sequence[float] = ()) -> list[Request]:
    return [r for r in result.requests[2:] if r.time not in refetch_times]


@pytest.mark.parametrize(
    ("route", "end_name"),
    [(TAW_HUH, "Hung Hom"), (HUH_TAW, "Tai Wai")],
    ids=["up", "down"],
)
def test_valid_journey_runs_to_estimated_arrival(
    monkeypatch: pytest.MonkeyPatch, route: Route, end_name: str
) -> None:
    result = run_journey(monkeypatch, route)

    assert result.exit_code == 0
    assert result.controller.state is JourneyState.COMPLETED
    assert result.lines[-1].text.startswith(f"Estimated arrival at {end_name}.")
    assert "not a confirmation of your physical location" in result.lines[-1].text
    assert result.lines[-1].time == 900
    assert set(result.source.directions) == {route.direction}
    assert len(result.lines_with("PREPARE TO GET OFF")) == 1
    queried: list[str] = []
    for request in result.requests[2:]:
        if not queried or queried[-1] != request.station:
            queried.append(request.station)
    assert queried == [s.code for s in route.stations[1:]]
    announced = [
        name
        for name in (s.name for s in route.stations[1:])
        if result.lines_with(f"Next station: {name}")
    ]
    assert announced == [s.name for s in route.stations[1:]]


def test_invalid_input_is_explained_and_retried_before_any_request(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = ["XXX", "HUH", "TAW", "TAW", "taw", "huh", ""]
    result = run_journey(monkeypatch, TAW_HUH, inputs=inputs)

    errors = result.lines_with("Cannot use that journey")
    assert len(errors) == 2
    assert "'XXX' is not a station" in errors[0].text
    assert "must be different" in errors[1].text
    assert all(line.requests == 0 for line in errors)
    assert result.lines_with("Route: Tai Wai (TAW) to Hung Hom (HUH)")
    assert result.requests[0].station == "TAW"
    assert result.exit_code == 0


def test_pre_boarding_estimate_is_shown_and_enter_is_required_before_tracking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    inputs = ["TAW", "HUH", "board", ""]
    result = run_journey(monkeypatch, TAW_HUH, inputs=inputs, enter_delay=15)

    enter_prompts = [p for p in result.prompts if p.text.startswith("Press Enter")]
    assert len(enter_prompts) == 2
    shown = "\n".join(line.text for line in result.lines[: enter_prompts[0].lines])
    assert "Route: Tai Wai (TAW) to Hung Hom (HUH) on the Tuen Ma Line, towards Tuen Mun" in shown
    assert "7 stops" in shown
    assert "Next suitable train at Tai Wai: expected at 16:01:00 (about 1 min from now)" in shown
    assert "cannot be identified with certainty" in shown
    assert "Boarding confirmed" not in shown
    assert all(p.requests == 1 for p in enter_prompts)
    assert "Please press Enter only" in result.text
    first_tracking = result.requests[1]
    assert first_tracking.station == "TAW"
    assert first_tracking.time == 30
    assert result.lines_with("Boarding confirmed")[0].requests == 2


def test_input_ending_before_enter_never_starts_tracking(monkeypatch: pytest.MonkeyPatch) -> None:
    result = run_journey(monkeypatch, TAW_HUH, inputs=["TAW", "HUH"])

    assert result.exit_code == 1
    assert len(result.requests) == 1
    assert "Boarding confirmed" not in result.text
    assert result.controller.state is JourneyState.PRE_BOARDING


@pytest.mark.parametrize(("error", "wording"), STOP_ERRORS)
def test_unavailable_data_before_boarding_prevents_the_journey(
    monkeypatch: pytest.MonkeyPatch, error: NextTrainError, wording: str
) -> None:
    result = run_journey(monkeypatch, TAW_HUH, failures={0: error})

    assert result.exit_code == 1
    assert "the journey cannot start" in result.text
    assert wording in result.text
    assert "No timetable fallback" in result.text
    assert "official MTR information" in result.text
    assert len(result.requests) == 1
    assert not any(p.text.startswith("Press Enter") for p in result.prompts)
    assert "Boarding confirmed" not in result.text
    assert result.controller.state is JourneyState.STOPPED


def test_no_train_listed_before_boarding_prevents_the_journey(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    only_past: list[Mapping[str, float]] = [
        {s.code: -60.0 + 120 * i for i, s in enumerate(TAW_HUH.stations)}
    ]
    result = run_journey(monkeypatch, TAW_HUH, trains=only_past)

    assert result.exit_code == 1
    assert "the journey cannot start" in result.text
    assert len(result.requests) == 1


def test_boarded_train_matched_as_second_entry_is_flagged_uncertain(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trains = timetable(TAW_HUH, 100.0)
    # A train 80 s ahead of the boarded one only shows up once the passenger has boarded, so
    # the boarded train is the second entry of the confirmation request.
    ahead = trains[0]
    trains[0] = {**ahead, "TAW": 20.0}

    def hide_from_preview(clock: FakeClock) -> Mutator:
        return lambda number, code, arrival: (
            400.0 if number == 0 and code == "TAW" and arrival == 20.0 else arrival
        )

    result = run_journey(
        monkeypatch, TAW_HUH, trains=trains, enter_delay=10, mutate=hide_from_preview
    )

    assert "expected at 16:01:40" in result.text
    boarding = result.lines_with("Boarding confirmed")[0]
    uncertain = [line for line in result.lines if line.text.startswith("UNCERTAIN: More than one")]
    assert uncertain
    assert uncertain[0].requests == boarding.requests
    assert result.exit_code == 0
    assert result.lines[-1].time == 940


def test_closely_spaced_trains_flag_uncertainty_during_tracking(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = run_journey(monkeypatch, TAW_HUH)

    flagged = result.lines_with("UNCERTAIN: Several trains could be yours")
    assert flagged
    assert "This estimate may not be your train." in flagged[0].text
    assert "UNCERTAIN" in result.text_before("Estimated arrival at")


def test_single_train_service_is_not_flagged_uncertain(monkeypatch: pytest.MonkeyPatch) -> None:
    result = run_journey(monkeypatch, TAW_HUH, trains=timetable(TAW_HUH, headway=900.0))

    assert result.exit_code == 0
    assert "UNCERTAIN" not in result.text


def test_one_routine_request_per_cycle_queries_the_advancing_station(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    trains = timetable(TAW_HUH)
    result = run_journey(monkeypatch, TAW_HUH, trains=trains)

    assert [r.time for r in result.requests[:2]] == [0, 0]
    routine = routine_requests(result, refetch_times=[880])
    assert [r.time for r in routine] == [30.0 * k for k in range(1, 30)]
    boarded = trains[1]
    for request in routine:
        expected = next(s.code for s in TAW_HUH.stations[1:] if boarded[s.code] > request.time)
        assert request.station == expected, request
    assert [r.station for r in routine[:5]] == ["HIK"] * 5
    assert routine[5].station == "DIH"


@pytest.mark.parametrize(
    ("last_arrival", "warning_time"),
    [(900.0, 810.0), (899.0, 780.0)],
    ids=["exactly-120s-no-warning", "119s-warning"],
)
def test_warning_is_strictly_below_two_minutes_and_printed_once(
    monkeypatch: pytest.MonkeyPatch, last_arrival: float, warning_time: float
) -> None:
    trains = timetable(TAW_HUH, last_arrival=last_arrival)
    result = run_journey(monkeypatch, TAW_HUH, trains=trains)

    warnings = result.lines_with("PREPARE TO GET OFF")
    assert [w.time for w in warnings] == [warning_time]
    assert "Hung Hom is your destination" in warnings[0].text
    destination_estimates = result.lines_with("Next station: Hung Hom (your destination)")
    assert destination_estimates[0].time == 780
    assert len(destination_estimates) >= 3
    assert result.exit_code == 0


def test_exceptional_refetch_happens_20s_before_arrival_off_the_routine_grid(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = run_journey(monkeypatch, TAW_HUH)

    times = [r.time for r in result.requests if r.station == "HUH"]
    assert times == [780, 810, 840, 870, 880]
    assert result.requests[-1].time == 880
    routine = routine_requests(result, refetch_times=[880])
    assert all(r.time % 30 == 0 for r in routine)
    assert result.lines[-1].time == 900
    assert result.clock.now() == 900


def test_threshold_already_reached_refetches_immediately_and_completes_at_its_timestamp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    # At 840 the arrival is re-estimated as 855, i.e. already inside the 20 s window.
    result = run_journey(monkeypatch, TAW_HUH, mutate=shift({840.0: -45.0}, station="HUH"))

    assert [r.time for r in result.requests if r.station == "HUH"] == [780, 810, 840, 840]
    assert result.exit_code == 0
    assert result.lines[-1].time == 855
    assert result.requests[-1].time == 840


def test_completion_waits_for_the_refetched_arrival_timestamp(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = run_journey(monkeypatch, TAW_HUH, mutate=shift({880.0: 25.0}, station="HUH"))

    assert result.exit_code == 0
    assert result.lines[-1].text.startswith("Estimated arrival at Hung Hom.")
    assert result.lines[-1].time == 925
    assert result.lines_with("Estimated arrival at")[0].time != 900
    assert "16:15:25" not in result.text_before("Estimated arrival at")


def test_routine_refreshes_continue_while_waiting_and_update_the_completion_time(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    changes = {880.0: 25.0, 900.0: 50.0}
    result = run_journey(monkeypatch, TAW_HUH, mutate=shift(changes, station="HUH"))

    assert [r.time for r in result.requests if r.station == "HUH"] == [
        780,
        810,
        840,
        870,
        880,
        900,
        930,
    ]
    assert result.exit_code == 0
    assert result.lines[-1].time == 950
    refreshed_while_waiting = [
        line.time for line in result.lines if line.time >= 880 and "Last refreshed" in line.text
    ]
    assert refreshed_while_waiting == [880, 900, 930]
    assert result.requests[-1].time == 930


def test_destination_arrival_time_is_not_shown_before_completion(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    result = run_journey(monkeypatch, TAW_HUH)

    before = result.text_before("Estimated arrival at")
    assert "16:15:00" not in before
    assert "Hung Hom, estimated arrival" not in result.text
    assert "Next station: Hung Hom (your destination)." in before
    assert "estimated arrival 16:13:00" in before


@pytest.mark.parametrize(("error", "wording"), STOP_ERRORS)
def test_request_failure_during_tracking_stops_immediately(
    monkeypatch: pytest.MonkeyPatch, error: NextTrainError, wording: str
) -> None:
    baseline = run_journey(monkeypatch, TAW_HUH)
    failing = baseline.request_index(90)
    result = run_journey(monkeypatch, TAW_HUH, failures={failing: error})

    assert_stopped(result, 90, failing)
    assert wording in result.text
    assert "PREPARE TO GET OFF" not in result.text
    stale = result.lines_with("STALE last estimate")
    assert len(stale) == 1
    assert "between Tai Wai and Hin Keng" in stale[0].text
    assert result.lines[-3].text.startswith("STALE last estimate")


@pytest.mark.parametrize(
    "error", [NetworkError("down"), HttpError(500)], ids=["network", "http-500"]
)
def test_failure_during_the_exceptional_refetch_stops_without_completion(
    monkeypatch: pytest.MonkeyPatch, error: NextTrainError
) -> None:
    baseline = run_journey(monkeypatch, TAW_HUH)
    failing = baseline.request_index(880, "HUH")
    result = run_journey(monkeypatch, TAW_HUH, failures={failing: error})

    assert_stopped(result, 880, failing)
    assert len(result.lines_with("PREPARE TO GET OFF")) == 1
    assert "STALE last estimate" in result.text
    assert all("PREPARE TO GET OFF" not in line.text for line in result.lines[-6:])


@pytest.mark.parametrize(
    "error",
    [ServiceAlertError("Special train service"), DataUnavailableError("none")],
    ids=["service-alert", "no-data"],
)
def test_failure_while_waiting_cancels_the_pending_completion(
    monkeypatch: pytest.MonkeyPatch, error: NextTrainError
) -> None:
    delayed = shift({880.0: 25.0}, station="HUH")
    baseline = run_journey(monkeypatch, TAW_HUH, mutate=delayed)
    failing = baseline.request_index(900, "HUH")
    assert baseline.controller.state is JourneyState.COMPLETED
    result = run_journey(monkeypatch, TAW_HUH, mutate=delayed, failures={failing: error})

    assert_stopped(result, 900, failing)
    assert len(result.lines_with("PREPARE TO GET OFF")) == 1
    assert "STALE last estimate" in result.text
    assert result.clock.now() < 925


@pytest.mark.parametrize(
    ("time", "station"), [(90, None), (880, "HUH")], ids=["tracking", "refetch"]
)
def test_no_matching_train_stops_tracking(
    monkeypatch: pytest.MonkeyPatch, time: float, station: str | None
) -> None:
    baseline = run_journey(monkeypatch, TAW_HUH)
    failing = baseline.request_index(time, station)
    result = run_journey(monkeypatch, TAW_HUH, mutate=shift({float(time): 1000.0}))

    assert_stopped(result, time, failing)
    assert "STALE last estimate" in result.text
