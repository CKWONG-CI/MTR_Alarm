import pytest
from mtr_alarm.lines import (
    TML,
    SameStationError,
    UnknownStationError,
    UnsupportedJourneyError,
    build_route,
)


def test_codes_are_normalized_to_uppercase() -> None:
    route = build_route(" taw ", "huH")
    assert route.start.code == "TAW"
    assert route.destination.code == "HUH"


def test_up_route_lists_stations_in_order() -> None:
    route = build_route("TAW", "HUH")
    assert route.direction == "UP"
    assert [s.code for s in route.stations] == [
        "TAW", "HIK", "DIH", "KAT", "SUW", "TKW", "HOM", "HUH"
    ]  # fmt: skip
    assert route.terminus.code == "TUM"


def test_down_route_reverses_order() -> None:
    route = build_route("HUH", "TAW")
    assert route.direction == "DOWN"
    assert [s.code for s in route.stations] == [
        "HUH", "HOM", "TKW", "SUW", "KAT", "DIH", "HIK", "TAW"
    ]  # fmt: skip
    assert route.terminus.code == "WKS"


def test_terminal_to_terminal_routes_cover_the_whole_line() -> None:
    up = build_route("WKS", "TUM")
    down = build_route("TUM", "WKS")
    assert (up.direction, len(up.stations)) == ("UP", 27)
    assert (down.direction, len(down.stations)) == ("DOWN", 27)
    assert up.stations[::-1] == down.stations


def test_adjacent_stations_form_a_two_station_route() -> None:
    route = build_route("WKS", "MOS")
    assert [s.code for s in route.stations] == ["WKS", "MOS"]


def test_tml_has_unique_codes() -> None:
    codes = [s.code for s in TML.stations]
    assert len(codes) == len(set(codes)) == 27


@pytest.mark.parametrize("start,destination", [("XXX", "HUH"), ("TAW", "CEN"), ("", "HUH")])
def test_unknown_station_is_rejected(start: str, destination: str) -> None:
    with pytest.raises(UnknownStationError):
        build_route(start, destination)


def test_identical_endpoints_are_rejected_after_normalization() -> None:
    with pytest.raises(SameStationError):
        build_route("taw", "TAW")


def test_unsupported_line_is_rejected() -> None:
    with pytest.raises(UnsupportedJourneyError):
        build_route("CEN", "ADM", line="ISL")


def test_train_destination_must_reach_the_journey_destination() -> None:
    up = build_route("TAW", "HUH")
    assert up.train_reaches_destination("TUM")
    assert up.train_reaches_destination("HUH")
    assert not up.train_reaches_destination("TAW")
    assert not up.train_reaches_destination("WKS")
    assert not up.train_reaches_destination("CEN")
    down = build_route("HUH", "TAW")
    assert down.train_reaches_destination("WKS")
    assert not down.train_reaches_destination("TUM")
