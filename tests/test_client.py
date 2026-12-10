from __future__ import annotations

from typing import Any

import pytest
import requests
from mtr_alarm.client import (
    API_URL,
    DataUnavailableError,
    HttpError,
    MalformedResponseError,
    NetworkError,
    NextTrainClient,
    RequestTimeoutError,
    ServiceAlertError,
)

SYS = "2026-12-10 16:00:08"
CURR = "2026-12-10 16:00:00"


class FakeResponse:
    def __init__(self, payload: Any = None, status_code: int = 200, bad_json: bool = False) -> None:
        self.payload = payload
        self.status_code = status_code
        self.bad_json = bad_json

    def json(self) -> Any:
        if self.bad_json:
            raise ValueError("not json")
        return self.payload


class FakeHttp:
    def __init__(self, result: FakeResponse | Exception) -> None:
        self.result = result
        self.calls: list[tuple[str, dict[str, str], float]] = []

    def __call__(self, url: str, params: dict[str, str], timeout: float) -> FakeResponse:
        self.calls.append((url, params, timeout))
        if isinstance(self.result, Exception):
            raise self.result
        return self.result


def entry(time: str = "2026-12-10 16:03:00", **overrides: Any) -> dict[str, Any]:
    base = {"seq": "1", "dest": "TUM", "plat": "1", "time": time, "ttnt": "3", "valid": "Y"}
    return {**base, **overrides}


def payload(trains: Any, direction: str = "UP", **overrides: Any) -> dict[str, Any]:
    station: dict[str, Any] = {"curr_time": CURR, "sys_time": SYS}
    if trains is not None:
        station[direction] = trains
    body: dict[str, Any] = {
        "sys_time": SYS,
        "curr_time": CURR,
        "data": {"TML-TAW": station},
        "status": 1,
        "message": "successful",
        "isdelay": "N",
    }
    body.update(overrides)
    return body


def client_for(
    result: FakeResponse | Exception, timeout: float = 7.0
) -> tuple[NextTrainClient, FakeHttp]:
    http = FakeHttp(result)
    return NextTrainClient("TML", http_get=http, timeout=timeout), http


def test_valid_response_becomes_sorted_observation() -> None:
    later = entry("2026-12-10 16:06:00", seq="2")
    sooner = entry("2026-12-10 16:00:00", seq="1", ttnt="0")
    client, http = client_for(FakeResponse(payload([later, sooner])))

    obs = client.fetch_observation("taw", "UP")

    assert obs.station == "TAW" and obs.direction == "UP"
    assert [t.arrival.strftime("%H:%M:%S") for t in obs.trains] == ["16:00:00", "16:06:00"]
    assert obs.trains[0].arrival.utcoffset().total_seconds() == 8 * 3600  # type: ignore[union-attr]
    assert obs.response_time.strftime("%H:%M:%S") == "16:00:00"
    assert obs.reference_time.strftime("%H:%M:%S") == "16:00:08"
    assert http.calls == [(API_URL, {"line": "TML", "sta": "TAW", "lang": "EN"}, 7.0)]


def test_default_timeout_is_finite() -> None:
    http = FakeHttp(FakeResponse(payload([entry()])))
    NextTrainClient("TML", http_get=http).fetch_observation("TAW", "UP")
    assert 0 < http.calls[0][2] < 60


def test_timeout_and_network_errors_are_distinct() -> None:
    client, _ = client_for(requests.Timeout("slow"))
    with pytest.raises(RequestTimeoutError):
        client.fetch_observation("TAW", "UP")
    client, _ = client_for(requests.ConnectionError("down"))
    with pytest.raises(NetworkError) as info:
        client.fetch_observation("TAW", "UP")
    assert not isinstance(info.value, RequestTimeoutError)


@pytest.mark.parametrize("status", [429, 500])
def test_http_errors_expose_the_status(status: int) -> None:
    client, _ = client_for(FakeResponse(status_code=status))
    with pytest.raises(HttpError) as info:
        client.fetch_observation("TAW", "UP")
    assert info.value.status_code == status


@pytest.mark.parametrize("response", [FakeResponse(bad_json=True), FakeResponse(["x"])])
def test_non_object_json_is_malformed(response: FakeResponse) -> None:
    client, _ = client_for(response)
    with pytest.raises(MalformedResponseError):
        client.fetch_observation("TAW", "UP")


def test_special_service_alert_is_explicit() -> None:
    body = {"status": 0, "message": "Special train service arrangements", "url": "https://x"}
    client, _ = client_for(FakeResponse(body))
    with pytest.raises(ServiceAlertError) as info:
        client.fetch_observation("TAW", "UP")
    assert info.value.url == "https://x"
    assert "Special" in info.value.message


def test_suspended_station_alert_without_url() -> None:
    client, _ = client_for(FakeResponse({"status": 0, "message": "TAW station is suspended"}))
    with pytest.raises(ServiceAlertError) as info:
        client.fetch_observation("TAW", "UP")
    assert info.value.url is None


@pytest.mark.parametrize("status", [None, 2, "1", True])
def test_unexpected_status_is_malformed(status: Any) -> None:
    client, _ = client_for(FakeResponse(payload([entry()], status=status)))
    with pytest.raises(MalformedResponseError):
        client.fetch_observation("TAW", "UP")


def test_missing_requested_station_is_malformed() -> None:
    body = payload([entry()])
    body["data"] = {"TML-TUM": body["data"]["TML-TAW"]}
    client, _ = client_for(FakeResponse(body))
    with pytest.raises(MalformedResponseError):
        client.fetch_observation("TAW", "UP")


@pytest.mark.parametrize("bad", ["yesterday", None, 5])
def test_malformed_station_time_is_malformed(bad: Any) -> None:
    body = payload([entry()])
    body["data"]["TML-TAW"]["curr_time"] = bad
    client, _ = client_for(FakeResponse(body))
    with pytest.raises(MalformedResponseError):
        client.fetch_observation("TAW", "UP")


def test_data_absence_response_is_unavailable_not_out_of_service() -> None:
    body = {
        "sys_time": "-",
        "curr_time": "-",
        "data": {"TML-TAW": {"curr_time": "-", "sys_time": "-"}},
        "status": 1,
        "message": "successful",
        "isdelay": "Y",
    }
    client, _ = client_for(FakeResponse(body))
    with pytest.raises(DataUnavailableError):
        client.fetch_observation("TAW", "UP")


def test_delay_flag_makes_data_unavailable() -> None:
    client, _ = client_for(FakeResponse(payload([entry()], isdelay="Y")))
    with pytest.raises(DataUnavailableError):
        client.fetch_observation("TAW", "UP")


@pytest.mark.parametrize("trains", [None, []])
def test_missing_or_empty_direction_is_unavailable(trains: Any) -> None:
    client, _ = client_for(FakeResponse(payload(trains)))
    with pytest.raises(DataUnavailableError):
        client.fetch_observation("TAW", "UP")


def test_other_direction_data_is_not_used() -> None:
    client, _ = client_for(FakeResponse(payload([entry()], direction="DOWN")))
    with pytest.raises(DataUnavailableError):
        client.fetch_observation("TAW", "UP")


def test_non_list_direction_is_malformed() -> None:
    client, _ = client_for(FakeResponse(payload({"seq": "1"})))
    with pytest.raises(MalformedResponseError):
        client.fetch_observation("TAW", "UP")


def test_unusable_entries_are_dropped_but_usable_ones_remain() -> None:
    trains = [
        entry(valid="N"),
        entry(time="-"),
        entry(time="garbage"),
        entry(time="2026-12-10 15:59:59"),
        entry(dest=""),
        "not a dict",
        entry("2026-12-10 16:05:00", seq="9", plat="2"),
    ]
    client, _ = client_for(FakeResponse(payload(trains)))
    obs = client.fetch_observation("TAW", "UP")
    assert len(obs.trains) == 1
    assert obs.trains[0].seq == 9 and obs.trains[0].platform == "2"


def test_all_entries_unusable_is_unavailable() -> None:
    client, _ = client_for(FakeResponse(payload([entry(valid="N"), entry(time="-")])))
    with pytest.raises(DataUnavailableError):
        client.fetch_observation("TAW", "UP")
