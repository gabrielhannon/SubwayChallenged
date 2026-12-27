"""Timetable records and planned-versus-actual event evaluation."""

from __future__ import annotations

from dataclasses import dataclass
import json
import math
from pathlib import Path
from typing import Iterable

from .blocks import Conflict, Hold


def _require_finite(name: str, value: float) -> None:
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")


@dataclass(frozen=True)
class StopTime:
    """Planned arrival and departure times for one station, in seconds."""

    station_name: str
    arrival_time: float | None = None
    departure_time: float | None = None

    def __post_init__(self) -> None:
        if not self.station_name or not self.station_name.strip():
            raise ValueError("stop station name must not be empty")
        if self.arrival_time is None and self.departure_time is None:
            raise ValueError("a stop must have an arrival or departure time")
        for field, value in (
            ("arrival_time", self.arrival_time),
            ("departure_time", self.departure_time),
        ):
            if value is not None:
                _require_finite(field, value)
                if value < 0.0:
                    raise ValueError(f"{field} must not be negative")
        if (
            self.arrival_time is not None
            and self.departure_time is not None
            and self.departure_time < self.arrival_time
        ):
            raise ValueError("stop departure_time must not precede arrival_time")


@dataclass(frozen=True)
class ScheduledTrip:
    """One planned trip and the movement profile used to simulate it."""

    trip_id: str
    route_name: str
    direction: str
    departure_time: float
    stop_times: tuple[StopTime, ...]
    speed: float
    acceleration: float
    braking: float
    dwell_time: float

    def __post_init__(self) -> None:
        if not self.trip_id or not self.trip_id.strip():
            raise ValueError("trip_id must not be empty")
        if not self.route_name or not self.route_name.strip():
            raise ValueError("route_name must not be empty")
        if self.direction not in {"forward", "reverse"}:
            raise ValueError("direction must be 'forward' or 'reverse'")
        for field, value in (
            ("departure_time", self.departure_time),
            ("speed", self.speed),
            ("acceleration", self.acceleration),
            ("braking", self.braking),
            ("dwell_time", self.dwell_time),
        ):
            _require_finite(field, value)
        if self.departure_time < 0.0:
            raise ValueError("departure_time must not be negative")
        if self.speed <= 0.0:
            raise ValueError("speed must be greater than zero")
        if self.acceleration <= 0.0:
            raise ValueError("acceleration must be greater than zero")
        if self.braking <= 0.0:
            raise ValueError("braking must be greater than zero")
        if self.dwell_time < 0.0:
            raise ValueError("dwell_time must not be negative")

        stop_times = tuple(self.stop_times)
        object.__setattr__(self, "stop_times", stop_times)
        if len(stop_times) < 2:
            raise ValueError("a scheduled trip must include at least two stops")
        station_names = tuple(stop.station_name for stop in stop_times)
        if len(set(station_names)) != len(station_names):
            raise ValueError("a scheduled trip must not visit a station more than once")
        if stop_times[0].arrival_time is not None:
            raise ValueError("the origin stop must not have a planned arrival time")
        if stop_times[0].departure_time is None:
            raise ValueError("the origin stop must have a planned departure time")
        if not math.isclose(
            stop_times[0].departure_time,
            self.departure_time,
            rel_tol=0.0,
            abs_tol=1e-9,
        ):
            raise ValueError("departure_time must match the origin stop departure")
        if stop_times[-1].arrival_time is None:
            raise ValueError("the destination stop must have a planned arrival time")
        if stop_times[-1].departure_time is not None:
            raise ValueError("the destination stop must not have a planned departure")
        for stop in stop_times[1:-1]:
            if stop.arrival_time is None or stop.departure_time is None:
                raise ValueError("intermediate stops require arrival and departure times")

        ordered_times = [
            time
            for stop in stop_times
            for time in (stop.arrival_time, stop.departure_time)
            if time is not None
        ]
        if any(later < earlier for earlier, later in zip(ordered_times, ordered_times[1:])):
            raise ValueError("scheduled stop times must be nondecreasing")

    def validate_route(self, route_station_names: tuple[str, ...]) -> None:
        """Ensure the planned stops follow the selected route and direction."""
        expected = tuple(route_station_names)
        if self.direction == "reverse":
            expected = tuple(reversed(expected))
        actual = tuple(stop.station_name for stop in self.stop_times)
        if actual != expected:
            raise ValueError(
                f"trip {self.trip_id!r} stops must follow route order for "
                f"direction {self.direction!r}"
            )


@dataclass(frozen=True)
class Timetable:
    """An immutable collection of scheduled trips with unique identifiers."""

    trips: tuple[ScheduledTrip, ...]

    def __post_init__(self) -> None:
        trips = tuple(self.trips)
        object.__setattr__(self, "trips", trips)
        if not trips:
            raise ValueError("a timetable must include at least one trip")
        trip_ids = tuple(trip.trip_id for trip in trips)
        if len(set(trip_ids)) != len(trip_ids):
            raise ValueError("trip IDs must be unique within a timetable")

    @classmethod
    def from_json_file(cls, path: str | Path) -> Timetable:
        """Load a JSON timetable using station names and seconds from time zero."""
        try:
            data = json.loads(Path(path).read_text(encoding="utf-8"))
        except (OSError, json.JSONDecodeError) as error:
            raise ValueError(f"could not read timetable JSON: {error}") from error
        if not isinstance(data, dict) or not isinstance(data.get("trips"), list):
            raise ValueError("timetable JSON must contain a 'trips' list")

        trips: list[ScheduledTrip] = []
        try:
            for trip_data in data["trips"]:
                if not isinstance(trip_data, dict):
                    raise ValueError("each timetable trip must be an object")
                stop_data = trip_data["stop_times"]
                if not isinstance(stop_data, list):
                    raise ValueError("trip 'stop_times' must be a list")
                stop_times = tuple(
                    StopTime(
                        station_name=stop["station"],
                        arrival_time=stop.get("arrival_time"),
                        departure_time=stop.get("departure_time"),
                    )
                    for stop in stop_data
                    if isinstance(stop, dict)
                )
                if len(stop_times) != len(stop_data):
                    raise ValueError("each stop time must be an object")
                trips.append(
                    ScheduledTrip(
                        trip_id=trip_data["trip_id"],
                        route_name=trip_data["route_name"],
                        direction=trip_data["direction"],
                        departure_time=trip_data["departure_time"],
                        stop_times=stop_times,
                        speed=trip_data["speed"],
                        acceleration=trip_data["acceleration"],
                        braking=trip_data["braking"],
                        dwell_time=trip_data["dwell_time"],
                    )
                )
        except (KeyError, TypeError) as error:
            raise ValueError(f"invalid timetable JSON field: {error}") from error
        return cls(tuple(trips))


@dataclass(frozen=True)
class SimulationEvent:
    """An observed train arrival or departure at a station."""

    trip_id: str
    station_name: str
    kind: str
    time: float

    def __post_init__(self) -> None:
        if not self.trip_id or not self.trip_id.strip():
            raise ValueError("event trip_id must not be empty")
        if not self.station_name or not self.station_name.strip():
            raise ValueError("event station_name must not be empty")
        if self.kind not in {"arrival", "departure"}:
            raise ValueError("event kind must be 'arrival' or 'departure'")
        _require_finite("event time", self.time)
        if self.time < 0.0:
            raise ValueError("event time must not be negative")


@dataclass(frozen=True)
class StopDelay:
    """One planned stop event matched with its observed time, if available."""

    trip_id: str
    station_name: str
    kind: str
    planned_time: float
    actual_time: float | None
    delay_seconds: float | None


@dataclass(frozen=True)
class TimetableEvaluation:
    """Schedule adherence and resource conflicts observed in one run."""

    delays: tuple[StopDelay, ...]
    conflicts: tuple[Conflict, ...]
    holds: tuple[Hold, ...]
    advisories: tuple[ShiftAdvisory, ...]


@dataclass(frozen=True)
class ShiftAdvisory:
    """A suggested departure shift at the stop where a train was held."""

    trip_id: str
    station_name: str
    event_kind: str
    recommended_shift_seconds: float
    resource_kind: str
    resource_id: tuple[str, ...]
    blocking_trip_ids: tuple[str, ...]


class TimetableEvaluator:
    """Match observed events to planned stop times and calculate delay."""

    @staticmethod
    def evaluate(
        timetable: Timetable | Iterable[ScheduledTrip],
        actual_events: Iterable[SimulationEvent],
        conflicts: Iterable[Conflict] = (),
        holds: Iterable[Hold] = (),
    ) -> TimetableEvaluation:
        trips = timetable.trips if isinstance(timetable, Timetable) else tuple(timetable)
        actual_by_key: dict[tuple[str, str, str], float] = {}
        for event in actual_events:
            key = (event.trip_id, event.station_name, event.kind)
            actual_by_key.setdefault(key, event.time)

        delays: list[StopDelay] = []
        for trip in trips:
            for stop in trip.stop_times:
                for kind, planned_time in (
                    ("arrival", stop.arrival_time),
                    ("departure", stop.departure_time),
                ):
                    if planned_time is None:
                        continue
                    actual_time = actual_by_key.get((trip.trip_id, stop.station_name, kind))
                    delays.append(
                        StopDelay(
                            trip_id=trip.trip_id,
                            station_name=stop.station_name,
                            kind=kind,
                            planned_time=planned_time,
                            actual_time=actual_time,
                            delay_seconds=(
                                None if actual_time is None else actual_time - planned_time
                            ),
                        )
                    )
        hold_records = tuple(holds)
        advisories = tuple(
            ShiftAdvisory(
                trip_id=hold.trip_id,
                station_name=hold.affected_stop,
                event_kind="departure",
                recommended_shift_seconds=hold.hold_duration,
                resource_kind=hold.resource_kind,
                resource_id=hold.resource_id,
                blocking_trip_ids=hold.blocking_trip_ids,
            )
            for hold in hold_records
        )
        return TimetableEvaluation(
            tuple(delays), tuple(conflicts), hold_records, advisories
        )


__all__ = [
    "ScheduledTrip",
    "SimulationEvent",
    "StopDelay",
    "StopTime",
    "ShiftAdvisory",
    "Timetable",
    "TimetableEvaluation",
    "TimetableEvaluator",
]