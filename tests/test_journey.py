from __future__ import annotations

from collections.abc import Callable, Mapping, Sequence

import pytest
from mtr_alarm.client import (
    DataUnavailableError,
    HttpError,
    NetworkError,
    NextTrainError,
    Observation,
    RequestTimeoutError,
    ServiceAlertError,
)
from mtr_alarm.journey import (
    JourneyController,
    JourneyState,
    JourneyUnavailableError,
    failure_message,
)
from mtr_alarm.lines import build_route
from mtr_alarm.tracking import Estimate

from tests.helpers import FakeClock, FakeSource, RecordingOutput, observation

ROUTE = build_route("TAW", "HIK")  # one hop: the destination is the first station queried

# The boarded train reaches TAW at 180 s and HIK at 330 s; the next train follows well behind.
TIMETABLE = [{"TAW": 180.0, "HIK": 330.0}, {"TAW": 550.0, "HIK": 700.0}]


def make(
    failures: Mapping[int, NextTrainError] | None = None,
    mutate: Callable[[int, str, float], float] | None = None,
    timetable: Sequence[Mapping[str, float]] | None = None,
) -> tuple[JourneyController, FakeSource, FakeClock, RecordingOutput]:
    clock = FakeClock()
    source = FakeSource(ROUTE, clock, timetable or TIMETABLE, failures, mutate)
    output = RecordingOutput()
    return JourneyController(ROUTE, source, clock, output), source, clock, output


def board(controller: JourneyController, clock: FakeClock, at_time: float = 170.0) -> bool:
    controller.prepare()
    clock.time = at_time
    return controller.confirm_boarding()


def estimates(output: RecordingOutput) -> list[Estimate]:
    return [e for kind, e in output.events if kind == "estimate" and isinstance(e, Estimate)]


def test_prepare_leaves_the_journey_pre_boarding_until_confirmed() -> None:
    controller, source, _, output = make()
    controller.prepare()
    assert controller.state is JourneyState.PRE_BOARDING
    assert [r.station for r in source.requests] == ["TAW"] and output.events == []


def test_full_journey_cadence_warning_refetch_and_completion() -> None:
    controller, source, clock, output = make()
    assert board(controller, clock)

    controller.run()

    assert controller.state is JourneyState.COMPLETED
    assert output.kinds().count("warning") == 1 and output.kinds()[-1] == "completed"
    times = [(r.time, r.station) for r in source.requests]
    assert times == [
        (0.0, "TAW"),  # pre-boarding
        (170.0, "TAW"),  # boarding
        (200.0, "HIK"),
        (230.0, "HIK"),
        (260.0, "HIK"),
        (290.0, "HIK"),
        (310.0, "HIK"),  # exceptional refetch 20 s before the 330 s arrival
        (320.0, "HIK"),  # routine refresh continues while waiting
    ]
    routine = [t for t, _ in times[1:] if t != 310.0]
    assert [b - a for a, b in zip(routine, routine[1:], strict=False)] == [30.0] * 5
    assert clock.time == 330.0
    assert controller.warning_issued


def test_warning_comes_from_the_first_estimate_below_two_minutes() -> None:
    controller, _, clock, output = make()
    board(controller, clock)
    controller.run()
    seen: list[str] = []
    for kind, payload in output.events:
        if kind == "estimate" and isinstance(payload, Estimate):
            seen.append(f"estimate:{payload.remaining.total_seconds():.0f}")
        elif kind == "warning":
            seen.append("warning")
    assert seen[:3] == ["estimate:130", "estimate:100", "warning"]


def test_threshold_already_reached_refetches_immediately_in_the_same_cycle() -> None:
    timetable = [{"TAW": 100.0, "HIK": 190.0}, {"TAW": 500.0, "HIK": 650.0}]
    controller, source, clock, output = make(timetable=timetable)
    controller.prepare()
    clock.time = 150.0  # the displayed train already left the list
    assert controller.confirm_boarding()
    controller.run()

    assert controller.state is JourneyState.COMPLETED
    assert [(r.time, r.station) for r in source.requests][-2:] == [(180.0, "HIK"), (180.0, "HIK")]
    assert clock.time == 190.0


def test_refetched_timestamp_decides_completion_time() -> None:
    def later_after_refetch(number: int, station: str, arrival: float) -> float:
        return arrival + 25 if number >= 6 and station == "HIK" else arrival

    controller, source, clock, output = make(mutate=later_after_refetch)
    board(controller, clock)
    controller.run()

    assert controller.state is JourneyState.COMPLETED
    assert clock.time == 355.0
    # Routine refreshes continued during the wait (320 s and 350 s) and nothing followed completion.
    assert [r.time for r in source.requests][-2:] == [320.0, 350.0]


@pytest.mark.parametrize("request_number", [2, 3, 4, 5])
def test_failure_during_tracking_stops_everything(request_number: int) -> None:
    controller, source, clock, output = make({request_number: NetworkError("down")})
    board(controller, clock)
    controller.run()

    assert controller.state is JourneyState.STOPPED
    assert output.kinds().count("stopped") == 1
    assert "completed" not in output.kinds()
    assert len(source.requests) == request_number + 1
    assert controller.monitor.completion_at is None and controller.monitor.refetch_at is None
    stopped_at = clock.time
    controller.run()
    assert len(source.requests) == request_number + 1 and clock.time == stopped_at


def test_first_failure_has_no_stale_estimate_and_later_ones_do() -> None:
    controller, _, clock, output = make({2: NetworkError("down")})
    board(controller, clock)
    controller.run()
    assert output.stop()[1] is None

    controller, _, clock, output = make({4: HttpError(500)})
    board(controller, clock)
    controller.run()
    reason, last = output.stop()
    assert "500" in reason and last is not None and last.next_station.code == "HIK"


def test_failure_during_the_exceptional_refetch_cancels_completion() -> None:
    controller, source, clock, output = make({6: RequestTimeoutError("slow")})
    board(controller, clock)
    controller.run()

    assert controller.state is JourneyState.STOPPED
    assert len(source.requests) == 7 and clock.time == 310.0
    assert output.kinds().count("warning") == 1  # warned earlier from fresh data
    assert "completed" not in output.kinds()


def test_failure_while_waiting_cancels_pending_completion() -> None:
    controller, source, clock, output = make({7: DataUnavailableError("empty")})
    board(controller, clock)
    controller.run()

    assert controller.state is JourneyState.STOPPED
    assert len(source.requests) == 8 and clock.time == 320.0
    assert "completed" not in output.kinds()
    assert controller.monitor.completion_at is None


def test_no_match_while_tracking_stops_with_the_reason() -> None:
    def drift(number: int, station: str, arrival: float) -> float:
        return arrival + 1000 if number >= 3 and station == "HIK" else arrival

    controller, source, clock, output = make(mutate=drift)
    board(controller, clock)
    controller.run()

    assert controller.state is JourneyState.STOPPED
    assert len(source.requests) == 4
    assert output.kinds()[-1] == "stopped"


def test_no_match_during_the_refetch_stops() -> None:
    def vanish(number: int, station: str, arrival: float) -> float:
        return arrival + 1000 if number == 6 else arrival

    controller, source, clock, output = make(mutate=vanish)
    board(controller, clock)
    controller.run()
    assert controller.state is JourneyState.STOPPED
    assert "completed" not in output.kinds()
    assert len(source.requests) == 7


def test_unavailable_live_data_before_boarding_prevents_the_journey() -> None:
    controller, source, clock, output = make({0: ServiceAlertError("suspended")})
    with pytest.raises(JourneyUnavailableError, match="suspended"):
        controller.prepare()
    assert controller.state is JourneyState.STOPPED
    with pytest.raises(RuntimeError):
        controller.confirm_boarding()
    assert len(source.requests) == 1 and output.events == []


def test_no_train_serving_the_destination_prevents_the_journey() -> None:
    class ShortWorkingSource:
        def fetch_observation(self, station: str, direction: str) -> Observation:
            return observation(ROUTE, station, 0, [60], destination="TAW")

    controller = JourneyController(ROUTE, ShortWorkingSource(), FakeClock(), RecordingOutput())
    with pytest.raises(JourneyUnavailableError):
        controller.prepare()
    assert controller.state is JourneyState.STOPPED


def test_failure_at_the_boarding_request_does_not_start_tracking() -> None:
    controller, source, clock, output = make({1: NetworkError("down")})
    assert board(controller, clock) is False
    assert controller.state is JourneyState.STOPPED
    controller.run()
    assert len(source.requests) == 2
    assert output.kinds() == ["stopped"]


def test_boarding_requires_a_successful_prepare() -> None:
    controller, _, _, _ = make()
    with pytest.raises(RuntimeError):
        controller.confirm_boarding()


def test_no_match_at_boarding_stops_before_tracking() -> None:
    controller, source, clock, output = make()
    controller.prepare()
    clock.time = 100.0
    source.timetable = [{"TAW": 900.0, "HIK": 1000.0}]
    assert controller.confirm_boarding() is False
    assert controller.state is JourneyState.STOPPED


@pytest.mark.parametrize(
    "error,expected",
    [
        (RequestTimeoutError("t"), "timed out"),
        (NetworkError("n"), "could not be reached"),
        (HttpError(429), "429"),
        (ServiceAlertError("Special arrangements"), "Special arrangements"),
        (DataUnavailableError("d"), "No usable live train data"),
    ],
)
def test_failure_messages_are_distinct_and_plain(error: NextTrainError, expected: str) -> None:
    assert expected in failure_message(error)
