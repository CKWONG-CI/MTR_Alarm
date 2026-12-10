"""Line-specific station data and generic direct-route construction."""

from __future__ import annotations

from dataclasses import dataclass


class RouteError(ValueError):
    """A journey cannot be built; the message is suitable for the passenger."""


class UnknownStationError(RouteError):
    pass


class SameStationError(RouteError):
    pass


class UnsupportedJourneyError(RouteError):
    pass


@dataclass(frozen=True)
class Station:
    code: str
    name: str


@dataclass(frozen=True)
class LineData:
    """A linear line. ``stations`` is ordered so that the API direction
    ``toward_last`` travels from index 0 to the end, and ``toward_first``
    travels the opposite way."""

    code: str
    name: str
    stations: tuple[Station, ...]
    toward_last: str = "UP"
    toward_first: str = "DOWN"

    def station(self, code: str) -> Station:
        normalized = code.strip().upper()
        for station in self.stations:
            if station.code == normalized:
                return station
        raise UnknownStationError(
            f"'{code.strip()}' is not a station on the {self.name}. "
            "Enter a three-letter station code such as TAW."
        )

    def index(self, code: str) -> int:
        return self.stations.index(self.station(code))


@dataclass(frozen=True)
class Route:
    """A direct journey, ordered from the start station to the destination."""

    line: LineData
    stations: tuple[Station, ...]
    direction: str

    @property
    def start(self) -> Station:
        return self.stations[0]

    @property
    def destination(self) -> Station:
        return self.stations[-1]

    @property
    def terminus(self) -> Station:
        """The end of the line in the direction of travel."""
        line_stations = self.line.stations
        return line_stations[-1] if self.direction == self.line.toward_last else line_stations[0]

    def index_of(self, code: str) -> int:
        for i, station in enumerate(self.stations):
            if station.code == code:
                return i
        raise ValueError(f"{code} is not on this route")

    def train_reaches_destination(self, train_destination: str) -> bool:
        """Whether a train showing ``train_destination`` runs at least as far as the
        passenger's destination in this direction."""
        try:
            train_index = self.line.index(train_destination)
        except UnknownStationError:
            return False
        destination_index = self.line.index(self.destination.code)
        if self.direction == self.line.toward_last:
            return train_index >= destination_index
        return train_index <= destination_index


# Order and codes: API specification v1.6 (TML station table, pages 4-5) and the MTR open-data
# file mtr_lines_and_stations.csv (direction UT, sequence 1-27). Direction semantics were verified
# against the live API: UP trains show destination TUM, DOWN trains show destination WKS.
TML = LineData(
    code="TML",
    name="Tuen Ma Line",
    stations=tuple(
        Station(code, name)
        for code, name in (
            ("WKS", "Wu Kai Sha"),
            ("MOS", "Ma On Shan"),
            ("HEO", "Heng On"),
            ("TSH", "Tai Shui Hang"),
            ("SHM", "Shek Mun"),
            ("CIO", "City One"),
            ("STW", "Sha Tin Wai"),
            ("CKT", "Che Kung Temple"),
            ("TAW", "Tai Wai"),
            ("HIK", "Hin Keng"),
            ("DIH", "Diamond Hill"),
            ("KAT", "Kai Tak"),
            ("SUW", "Sung Wong Toi"),
            ("TKW", "To Kwa Wan"),
            ("HOM", "Ho Man Tin"),
            ("HUH", "Hung Hom"),
            ("ETS", "East Tsim Sha Tsui"),
            ("AUS", "Austin"),
            ("NAC", "Nam Cheong"),
            ("MEF", "Mei Foo"),
            ("TWW", "Tsuen Wan West"),
            ("KSR", "Kam Sheung Road"),
            ("YUL", "Yuen Long"),
            ("LOP", "Long Ping"),
            ("TIS", "Tin Shui Wai"),
            ("SIH", "Siu Hong"),
            ("TUM", "Tuen Mun"),
        )
    ),
)

SUPPORTED_LINES: dict[str, LineData] = {TML.code: TML}


def build_route(start: str, destination: str, line: str = "TML") -> Route:
    """Build the direct route between two stations of ``line``.

    Raises a ``RouteError`` subclass for unsupported lines, unknown stations or identical
    endpoints; no route or station is ever substituted.
    """
    line_data = SUPPORTED_LINES.get(line.strip().upper())
    if line_data is None:
        raise UnsupportedJourneyError(
            f"Only direct journeys on the Tuen Ma Line are supported, not '{line}'."
        )
    start_station = line_data.station(start)
    destination_station = line_data.station(destination)
    if start_station == destination_station:
        raise SameStationError("The start and destination stations must be different.")

    start_index = line_data.stations.index(start_station)
    destination_index = line_data.stations.index(destination_station)
    if start_index < destination_index:
        stations = line_data.stations[start_index : destination_index + 1]
        direction = line_data.toward_last
    else:
        stations = tuple(reversed(line_data.stations[destination_index : start_index + 1]))
        direction = line_data.toward_first
    return Route(line=line_data, stations=stations, direction=direction)
