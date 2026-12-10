from __future__ import annotations

from mtr_alarm.alerts import ArrivalMonitor
from mtr_alarm.lines import build_route
from mtr_alarm.tracking import Estimate

from tests.helpers import at

ROUTE = build_route("TAW", "HIK")
PREVIOUS, DESTINATION = ROUTE.stations


def estimate(remaining: float, received_at: float = 100.0, destination: bool = True) -> Estimate:
    return Estimate(
        previous_station=PREVIOUS,
        next_station=DESTINATION,
        arrival=at(remaining),
        reference_time=at(0),
        received_at=received_at,
        is_destination=destination,
    )


def test_warning_boundary_is_strictly_less_than_two_minutes() -> None:
    assert not ArrivalMonitor().on_routine(estimate(120))
    assert ArrivalMonitor().on_routine(estimate(119))


def test_warning_needs_the_destination_to_be_next() -> None:
    assert not ArrivalMonitor().on_routine(estimate(30, destination=False))


def test_warning_is_issued_once_per_journey() -> None:
    monitor = ArrivalMonitor()
    assert monitor.on_routine(estimate(100))
    assert monitor.warning_issued
    assert not monitor.on_routine(estimate(70))
    assert not monitor.on_refetch(estimate(15))


def test_refetch_is_scheduled_twenty_seconds_before_arrival() -> None:
    monitor = ArrivalMonitor()
    monitor.on_routine(estimate(90, received_at=100))
    assert monitor.refetch_at == 170.0
    assert monitor.completion_at is None


def test_threshold_already_passed_leaves_the_refetch_due_immediately() -> None:
    monitor = ArrivalMonitor()
    monitor.on_routine(estimate(15, received_at=100))
    assert monitor.refetch_at is not None and monitor.refetch_at <= 100.0


def test_refetch_follows_the_latest_routine_estimate() -> None:
    monitor = ArrivalMonitor()
    monitor.on_routine(estimate(90, received_at=100))
    monitor.on_routine(estimate(75, received_at=130))
    assert monitor.refetch_at == 185.0


def test_non_destination_estimate_clears_a_pending_refetch() -> None:
    monitor = ArrivalMonitor()
    monitor.on_routine(estimate(90))
    monitor.on_routine(estimate(90, destination=False))
    assert monitor.refetch_at is None


def test_refetch_sets_completion_to_the_refreshed_timestamp() -> None:
    monitor = ArrivalMonitor()
    monitor.on_routine(estimate(90, received_at=100))
    monitor.on_refetch(estimate(25, received_at=170))
    assert monitor.refetch_at is None
    assert monitor.completion_at == 195.0
    assert monitor.waiting_for_arrival


def test_later_routine_estimates_update_completion_but_never_schedule_a_second_refetch() -> None:
    monitor = ArrivalMonitor()
    monitor.on_routine(estimate(90, received_at=100))
    monitor.on_refetch(estimate(25, received_at=170))
    monitor.on_routine(estimate(10, received_at=190))
    assert monitor.completion_at == 200.0
    assert monitor.refetch_at is None


def test_cancel_clears_pending_work_and_ignores_later_estimates() -> None:
    monitor = ArrivalMonitor()
    monitor.on_routine(estimate(90, received_at=100))
    monitor.on_refetch(estimate(25, received_at=170))
    monitor.cancel()
    assert monitor.completion_at is None and monitor.refetch_at is None
    assert not monitor.on_routine(estimate(10, received_at=180))
    assert not monitor.on_refetch(estimate(10, received_at=180))
    assert monitor.completion_at is None and monitor.refetch_at is None


def test_cancel_before_refetch_prevents_scheduling() -> None:
    monitor = ArrivalMonitor()
    monitor.on_routine(estimate(90))
    monitor.cancel()
    monitor.on_routine(estimate(80))
    assert monitor.refetch_at is None
