"""Next Train API client: request, validate and expose usable station observations."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any

import requests

API_URL = "https://rt.data.gov.hk/v1/transport/mtr/getSchedule.php"
DEFAULT_TIMEOUT_SECONDS = 10.0
# API timestamps carry no zone; they are Hong Kong time (UTC+8).
HONG_KONG = timezone(timedelta(hours=8))
_TIME_FORMAT = "%Y-%m-%d %H:%M:%S"


class NextTrainError(Exception):
    """Base class: no usable observation could be produced."""


class NetworkError(NextTrainError):
    pass


class RequestTimeoutError(NetworkError):
    pass


class HttpError(NextTrainError):
    def __init__(self, status_code: int) -> None:
        super().__init__(f"HTTP status {status_code}")
        self.status_code = status_code


class ServiceAlertError(NextTrainError):
    """The API explicitly reported status 0: special train service arrangements or a
    suspended station. This is the only explicit out-of-service signal the API documents."""

    def __init__(self, message: str, url: str | None = None) -> None:
        super().__init__(message)
        self.message = message
        self.url = url


class MalformedResponseError(NextTrainError):
    pass


class DataUnavailableError(NextTrainError):
    """The response was well formed but holds no usable live train data. This does not
    establish that service has ended."""


@dataclass(frozen=True)
class TrainEntry:
    """One usable arrival estimate. ``seq`` is the API's list position, not an identity."""

    arrival: datetime
    destination: str
    seq: int | None = None
    platform: str | None = None


@dataclass(frozen=True)
class Observation:
    """Validated arrivals at ``station`` for ``direction``, sorted by arrival time.

    ``response_time`` is the station ``curr_time``; every arrival is at or after it.
    ``reference_time`` is the later of ``curr_time`` and ``sys_time`` and is the "now" used to
    compute remaining times, so they are never overstated.
    """

    line: str
    station: str
    direction: str
    response_time: datetime
    reference_time: datetime
    trains: tuple[TrainEntry, ...]


def parse_api_time(value: object) -> datetime | None:
    """Parse ``YYYY-MM-DD HH:MM:SS`` Hong Kong time; ``None`` if absent or malformed."""
    if not isinstance(value, str):
        return None
    try:
        return datetime.strptime(value, _TIME_FORMAT).replace(tzinfo=HONG_KONG)
    except ValueError:
        return None


HttpGet = Callable[..., Any]


class NextTrainClient:
    def __init__(
        self,
        line: str = "TML",
        *,
        http_get: HttpGet = requests.get,
        timeout: float = DEFAULT_TIMEOUT_SECONDS,
        language: str = "EN",
    ) -> None:
        self._line = line.upper()
        self._http_get = http_get
        self._timeout = timeout
        self._language = language.upper()

    def fetch_observation(self, station: str, direction: str) -> Observation:
        station = station.upper()
        payload = self._request(station)
        return self._validate(payload, station, direction)

    def _request(self, station: str) -> dict[str, Any]:
        params = {"line": self._line, "sta": station, "lang": self._language}
        try:
            response = self._http_get(API_URL, params=params, timeout=self._timeout)
        except requests.Timeout as exc:
            raise RequestTimeoutError("The request to the Next Train API timed out.") from exc
        except requests.RequestException as exc:
            raise NetworkError(f"The Next Train API could not be reached: {exc}") from exc

        if response.status_code != 200:
            raise HttpError(response.status_code)
        try:
            payload = response.json()
        except ValueError as exc:
            raise MalformedResponseError("The response was not valid JSON.") from exc
        if not isinstance(payload, dict):
            raise MalformedResponseError("The response was not a JSON object.")
        return payload

    def _validate(self, payload: dict[str, Any], station: str, direction: str) -> Observation:
        status = payload.get("status")
        if status == 0 and not isinstance(status, bool):
            message = payload.get("message")
            url = payload.get("url")
            raise ServiceAlertError(
                message if isinstance(message, str) else "Service alert reported by the API.",
                url if isinstance(url, str) else None,
            )
        if status != 1 or isinstance(status, bool):
            raise MalformedResponseError(f"Unexpected API status: {status!r}.")

        data = payload.get("data")
        station_data = data.get(f"{self._line}-{station}") if isinstance(data, dict) else None
        if not isinstance(station_data, dict):
            raise MalformedResponseError(f"The response has no data for {self._line}-{station}.")

        response_time, reference_time = self._response_times(payload, station_data)
        if payload.get("isdelay") == "Y":
            raise DataUnavailableError("The API reports delayed data, so it is not live.")

        raw_trains = station_data.get(direction)
        if raw_trains is None:
            raise DataUnavailableError(f"The API lists no {direction} trains for {station}.")
        if not isinstance(raw_trains, list):
            raise MalformedResponseError(f"The {direction} train list is not a list.")

        trains = sorted(
            (
                entry
                for raw in raw_trains
                if (entry := _usable_entry(raw, response_time)) is not None
            ),
            key=lambda entry: entry.arrival,
        )
        if not trains:
            raise DataUnavailableError(f"No usable {direction} train estimates for {station}.")
        return Observation(
            self._line, station, direction, response_time, reference_time, tuple(trains)
        )

    @staticmethod
    def _response_times(
        payload: dict[str, Any], station_data: dict[str, Any]
    ) -> tuple[datetime, datetime]:
        raw = station_data.get("curr_time")
        if raw == "-":
            raise DataUnavailableError("The API reports no current time for this station.")
        curr_time = parse_api_time(raw)
        if curr_time is None:
            raise MalformedResponseError("The station time is missing or malformed.")
        sys_time = parse_api_time(station_data.get("sys_time", payload.get("sys_time")))
        return curr_time, max(curr_time, sys_time) if sys_time is not None else curr_time


def _usable_entry(raw: object, response_time: datetime) -> TrainEntry | None:
    """A train entry is usable when flagged valid, with a parseable arrival time that is not
    before the response time and a destination code. Other entries are dropped."""
    if not isinstance(raw, dict) or raw.get("valid") != "Y":
        return None
    arrival = parse_api_time(raw.get("time"))
    destination = raw.get("dest")
    if arrival is None or arrival < response_time:
        return None
    if not isinstance(destination, str) or not destination.strip():
        return None
    seq = raw.get("seq")
    platform = raw.get("plat")
    return TrainEntry(
        arrival=arrival,
        destination=destination.strip().upper(),
        seq=int(seq) if isinstance(seq, str) and seq.isdigit() else None,
        platform=platform if isinstance(platform, str) else None,
    )
