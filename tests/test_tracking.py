from __future__ import annotations

from datetime import timedelta

import pytest
from mtr_alarm.lines import Route, build_route
from mtr_alarm.tracking import (
    BoardingMatch,
    Estimate,
    MatchingConfig,
    NoMatch,
    Tracker,
    next_suitable_train,
)

from tests.helpers import at, observation


@pytest.fixture
def route() -> Route:
    return build_route("TAW", "HUH")  # TAW HIK DIH KAT SUW TKW HOM HUH, UP


def boarded(route: Route, arrival: float = 180) -> Tracker:
    """A tracker anchored at the start station with the boarded train arriving at ``arrival``."""
    tracker = Tracker(route)
    result = tracker.start(at(arrival), observation(route, "TAW", arrival, [arrival, 400]), 0.0)
    assert isinstance(result, BoardingMatch)
    return tracker


def estimate_of(result: Estimate | NoMatch) -> Estimate:
    assert isinstance(result, Estimate), result
    return result


def test_next_suitable_train_skips_trains_that_stop_short(route: Route) -> None:
    obs = observation(route, "TAW", 0, [60], destination="HIK")
    assert next_suitable_train(route, obs) is None
    mixed = observation(route, "TAW", 0, [90], destination="TUM")
    assert next_suitable_train(route, mixed) is not None


class TestInitialSelection:
    def test_single_train_near_expected_arrival(self, route: Route) -> None:
        tracker = Tracker(route)
        result = tracker.start(at(180), observation(route, "TAW", 170, [185, 400]), 0.0)
        assert result == BoardingMatch(at(185))

    def test_closest_entry_wins_and_multiple_are_flagged(self, route: Route) -> None:
        tracker = Tracker(route)
        result = tracker.start(at(180), observation(route, "TAW", 120, [150, 200]), 0.0)
        assert isinstance(result, BoardingMatch)
        assert result.arrival == at(200)
        assert result.uncertain and result.uncertainty_reason

    def test_departed_train_is_anchored_to_the_pre_boarding_estimate(self, route: Route) -> None:
        tracker = Tracker(route)
        result = tracker.start(at(100), observation(route, "TAW", 150, [330, 510]), 0.0)
        assert result == BoardingMatch(at(100))

    def test_differing_train_at_platform_is_uncertain(self, route: Route) -> None:
        tracker = Tracker(route)
        result = tracker.start(at(400), observation(route, "TAW", 150, [160, 700]), 0.0)
        assert isinstance(result, BoardingMatch)
        assert result.arrival == at(160) and result.uncertain

    def test_no_train_near_boarding_is_no_match(self, route: Route) -> None:
        tracker = Tracker(route)
        result = tracker.start(at(400), observation(route, "TAW", 150, [500, 800]), 0.0)
        assert isinstance(result, NoMatch)

    def test_trains_not_reaching_the_destination_are_ignored(self, route: Route) -> None:
        tracker = Tracker(route)
        obs = observation(route, "TAW", 170, [180], destination="HIK")
        assert isinstance(tracker.start(at(400), obs, 0.0), NoMatch)


class TestProgression:
    def test_first_request_after_boarding_targets_the_next_station(self, route: Route) -> None:
        tracker = boarded(route)
        assert tracker.station_to_query(30.0).code == "HIK"

    def test_non_first_entry_matches_when_earlier_one_is_implausible(self, route: Route) -> None:
        tracker = boarded(route)
        # 215 s is less than one minute after the boarded train's 180 s arrival: a train ahead.
        result = estimate_of(tracker.update(observation(route, "HIK", 30, [215, 330]), 30.0))
        assert result.arrival == at(330)
        assert not result.uncertain
        assert (result.previous_station.code, result.next_station.code) == ("TAW", "HIK")
        assert not result.is_destination

    def test_several_plausible_trains_flag_uncertainty_and_pick_the_earliest(
        self, route: Route
    ) -> None:
        tracker = boarded(route)
        result = estimate_of(tracker.update(observation(route, "HIK", 30, [330, 510]), 30.0))
        assert result.arrival == at(330)
        assert result.uncertain and result.uncertainty_reason

    def test_refresh_follows_the_closest_eta_and_keeps_the_station(self, route: Route) -> None:
        tracker = boarded(route)
        tracker.update(observation(route, "HIK", 30, [330, 700]), 30.0)
        assert tracker.station_to_query(60.0).code == "HIK"
        result = estimate_of(tracker.update(observation(route, "HIK", 60, [340, 700]), 60.0))
        assert result.arrival == at(340) and not result.uncertain

    def test_refresh_with_two_close_arrivals_is_uncertain(self, route: Route) -> None:
        tracker = boarded(route)
        tracker.update(observation(route, "HIK", 30, [330, 700]), 30.0)
        result = estimate_of(tracker.update(observation(route, "HIK", 60, [300, 380]), 60.0))
        assert result.arrival == at(300)
        assert result.uncertain

    def test_refresh_without_close_arrival_is_no_match(self, route: Route) -> None:
        tracker = boarded(route)
        tracker.update(observation(route, "HIK", 30, [330, 700]), 30.0)
        assert isinstance(tracker.update(observation(route, "HIK", 60, [700]), 60.0), NoMatch)

    def test_next_station_advances_after_estimated_arrival(self, route: Route) -> None:
        tracker = boarded(route)
        tracker.update(observation(route, "HIK", 30, [330, 700]), 30.0)
        tracker.update(observation(route, "HIK", 300, [330, 700]), 300.0)
        assert tracker.station_to_query(330.0).code == "DIH"
        result = estimate_of(tracker.update(observation(route, "DIH", 330, [450, 800]), 330.0))
        assert (result.previous_station.code, result.next_station.code) == ("HIK", "DIH")
        assert result.arrival == at(450)

    def test_advance_without_plausible_train_is_no_match(self, route: Route) -> None:
        tracker = boarded(route)
        assert isinstance(tracker.update(observation(route, "HIK", 30, [200]), 30.0), NoMatch)

    def test_arrival_beyond_the_hop_bound_is_not_plausible(self, route: Route) -> None:
        tracker = boarded(route)
        late = 180 + 481
        assert isinstance(tracker.update(observation(route, "HIK", 30, [late]), 30.0), NoMatch)
        wide = Tracker(route, MatchingConfig(max_hop=timedelta(minutes=10)))
        wide.start(at(180), observation(route, "TAW", 170, [180]), 0.0)
        assert isinstance(wide.update(observation(route, "HIK", 30, [late]), 30.0), Estimate)

    def test_observing_an_unexpected_station_is_rejected(self, route: Route) -> None:
        tracker = boarded(route)
        with pytest.raises(ValueError):
            tracker.update(observation(route, "DIH", 30, [330]), 30.0)

    def test_destination_is_flagged_and_stays_the_query_station(self, route: Route) -> None:
        short = build_route("TAW", "HIK")
        tracker = boarded(short)
        result = estimate_of(tracker.update(observation(short, "HIK", 30, [330]), 30.0))
        assert result.is_destination
        assert tracker.station_to_query(60.0).code == "HIK"
        # Later, the destination's earlier estimate is no longer listed: tracking cannot continue.
        outcome = tracker.update(observation(short, "HIK", 400, [700]), 400.0)
        assert isinstance(outcome, NoMatch)

    def test_down_direction_uses_reversed_order(self) -> None:
        down = build_route("HUH", "TAW")
        tracker = Tracker(down)
        obs = observation(down, "HUH", 10, [100, 300])
        assert isinstance(tracker.start(at(100), obs, 0.0), BoardingMatch)
        assert tracker.station_to_query(30.0).code == "HOM"
        result = estimate_of(tracker.update(observation(down, "HOM", 30, [250]), 30.0))
        assert (result.previous_station.code, result.next_station.code) == ("HUH", "HOM")


def test_estimate_remaining_never_negative_and_maps_to_local_clock(route: Route) -> None:
    tracker = boarded(route)
    result = estimate_of(tracker.update(observation(route, "HIK", 30, [330]), 40.0))
    assert result.remaining == timedelta(seconds=300)
    assert result.arrival_local == 340.0
    past = Estimate(result.previous_station, result.next_station, at(10), at(20), 5.0, False)
    assert past.remaining == timedelta(0)
