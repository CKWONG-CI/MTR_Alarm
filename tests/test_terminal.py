from __future__ import annotations

from collections.abc import Iterator

from mtr_alarm.journey import PreBoarding
from mtr_alarm.lines import build_route
from mtr_alarm.terminal import Terminal
from mtr_alarm.tracking import BoardingMatch, Estimate

from tests.helpers import at, train

ROUTE = build_route("TAW", "DIH")


class Script:
    """Scripted input and captured output."""

    def __init__(self, *answers: str) -> None:
        self.answers: Iterator[str] = iter(answers)
        self.prompts: list[str] = []
        self.lines: list[str] = []

    def read(self, prompt: str) -> str:
        self.prompts.append(prompt)
        try:
            return next(self.answers)
        except StopIteration:
            raise EOFError from None

    def terminal(self) -> Terminal:
        return Terminal(self.read, self.lines.append)

    @property
    def text(self) -> str:
        return "\n".join(self.lines)


def estimate(destination: bool = False, uncertain: bool = False) -> Estimate:
    return Estimate(
        previous_station=ROUTE.stations[0],
        next_station=ROUTE.stations[-1] if destination else ROUTE.stations[1],
        arrival=at(123),
        reference_time=at(60),
        received_at=0.0,
        is_destination=destination,
        uncertain=uncertain,
        uncertainty_reason="Several trains could be yours." if uncertain else None,
    )


def test_invalid_journeys_are_explained_and_prompted_again() -> None:
    script = Script("zzz", "HUH", "taw", "taw", "taw", "dih")
    route = script.terminal().prompt_route()
    assert route is not None
    assert (route.start.code, route.destination.code) == ("TAW", "DIH")
    assert "'zzz' is not a station" in script.text
    assert "must be different" in script.text
    assert script.text.count("Please try again") == 2


def test_input_ending_without_a_route_returns_none() -> None:
    assert Script("TAW").terminal().prompt_route() is None


def test_pre_boarding_shows_route_start_estimate_and_inference_note() -> None:
    script = Script()
    info = PreBoarding(ROUTE, train(180), at(0))
    script.terminal().show_pre_boarding(info)
    assert "Tai Wai (TAW) to Diamond Hill (DIH)" in script.text
    assert "towards Tuen Mun" in script.text
    assert "16:03:00 (about 3 min from now)" in script.text
    assert "inferred" in script.text and "cannot be identified with certainty" in script.text


def test_boarding_requires_a_plain_enter() -> None:
    script = Script("go", "  ", "")
    assert script.terminal().confirm_boarding() is True
    assert len(script.prompts) == 2
    assert "Enter only" in script.text


def test_boarding_confirmation_aborts_if_input_ends() -> None:
    assert Script().terminal().confirm_boarding() is False


def test_unavailable_before_boarding_refers_to_official_information_without_fallback() -> None:
    script = Script()
    script.terminal().show_unavailable("No usable live train data is available.")
    assert "journey cannot start" in script.text
    assert "No timetable fallback" in script.text and "official MTR" in script.text


def test_tracking_start_announces_inference_and_uncertainty() -> None:
    script = Script()
    script.terminal().tracking_started(ROUTE, BoardingMatch(at(1), True, "Two trains were due."))
    assert "inferred" in script.text and "UNCERTAIN: Two trains were due." in script.text


def test_routine_estimate_shows_location_next_station_arrival_and_refresh_time() -> None:
    script = Script()
    script.terminal().estimate(estimate())
    assert "between Tai Wai and Hin Keng" in script.text
    assert "Next station: Hin Keng, estimated arrival 16:02:03." in script.text
    assert "Last refreshed: 16:01:00" in script.text
    assert "UNCERTAIN" not in script.text


def test_destination_arrival_time_is_not_displayed_during_the_journey() -> None:
    script = Script()
    script.terminal().estimate(estimate(destination=True))
    assert "Next station: Diamond Hill (your destination)." in script.text
    assert "16:02:03" not in script.text


def test_uncertain_estimate_is_flagged() -> None:
    script = Script()
    script.terminal().estimate(estimate(uncertain=True))
    assert "UNCERTAIN: Several trains could be yours." in script.text
    assert "may not be your train" in script.text


def test_warning_is_prominent_and_estimate_based() -> None:
    script = Script()
    script.terminal().warning(estimate(destination=True))
    assert "PREPARE TO GET OFF" in script.text and "Diamond Hill" in script.text
    assert "less than 2 minutes" in script.text and "estimate" in script.text


def test_completion_says_estimated_not_confirmed() -> None:
    script = Script()
    script.terminal().completed(estimate(destination=True))
    assert "Estimated arrival at Diamond Hill" in script.text
    assert "not a confirmation of your physical location" in script.text


def test_stop_message_labels_stale_estimate_and_points_to_mtr() -> None:
    script = Script()
    script.terminal().stopped("The MTR Next Train service could not be reached.", estimate())
    assert "TRACKING STOPPED" in script.text and "could not be reached" in script.text
    assert "STALE" in script.text and "between Tai Wai and Hin Keng" in script.text
    assert "official MTR information" in script.text
    assert "will not resume automatically" in script.text


def test_stop_without_estimate_shows_no_stale_line() -> None:
    script = Script()
    script.terminal().stopped("No usable live train data is available.", None)
    assert "STALE" not in script.text
