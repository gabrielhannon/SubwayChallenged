"""Directed track-block and station-resource occupancy analysis."""

from __future__ import annotations

from dataclasses import dataclass
from enum import Enum
import math
from typing import Iterable, TYPE_CHECKING

if TYPE_CHECKING:
    from .timetable import ScheduledTrip, SimulationEvent, Timetable


class BlockPolicy(str, Enum):
    """Select whether resource overlaps are recorded or prevented."""

    PERMISSIVE = "permissive"
    PROTECTED = "protected"


@dataclass(frozen=True)
class ResourceInterval:
    """One trip's occupancy of a directed block or station resource."""

    resource_kind: str
    resource_id: tuple[str, ...]
    trip_id: str
    start_time: float
    end_time: float


@dataclass(frozen=True)
class Reservation:
    """A protected trip's reserved resource interval; end time is exclusive."""

    resource_kind: str
    resource_id: tuple[str, ...]
    trip_id: str
    start_time: float
    end_time: float


@dataclass(frozen=True)
class Conflict:
    """Overlapping use of a resource by more trips than its capacity allows."""

    resource_kind: str
    resource_id: tuple[str, ...]
    trip_ids: tuple[str, ...]
    start_time: float
    end_time: float
    hold_duration: float = 0.0
    affected_stop: str | None = None


@dataclass(frozen=True)
class Hold:
    """A train's wait at a stop and the resource use that caused the wait."""

    trip_id: str
    resource_kind: str
    resource_id: tuple[str, ...]
    blocking_trip_ids: tuple[str, ...]
    start_time: float
    end_time: float
    hold_duration: float
    affected_stop: str


class BlockManager:
    """Build occupancy intervals and report conflicts without altering movement."""

    def __init__(
        self,
        station_capacity: int = 1,
        station_dwell_seconds: float = 0.0,
        block_clearance_seconds: float = 0.0,
    ) -> None:
        if isinstance(station_capacity, bool) or not isinstance(station_capacity, int):
            raise ValueError("station_capacity must be a positive integer")
        if station_capacity < 1:
            raise ValueError("station_capacity must be a positive integer")
        if not math.isfinite(station_dwell_seconds) or station_dwell_seconds < 0.0:
            raise ValueError("station_dwell_seconds must be finite and nonnegative")
        if not math.isfinite(block_clearance_seconds) or block_clearance_seconds < 0.0:
            raise ValueError("block_clearance_seconds must be finite and nonnegative")
        self.station_capacity = station_capacity
        self.station_dwell_seconds = station_dwell_seconds
        self.block_clearance_seconds = block_clearance_seconds
        self.intervals: tuple[ResourceInterval, ...] = ()
        self.conflicts: tuple[Conflict, ...] = ()
        self.reservations: list[Reservation] = []
        self.holds: list[Hold] = []

    def earliest_available_time(
        self,
        resource_kind: str,
        resource_id: tuple[str, ...],
        requested_time: float,
        duration: float,
        capacity: int = 1,
    ) -> tuple[float, tuple[str, ...]]:
        """Return the earliest non-overlapping start and blocking trip IDs."""
        for field, value in (("requested_time", requested_time), ("duration", duration)):
            if not math.isfinite(value) or value < 0.0:
                raise ValueError(f"{field} must be finite and nonnegative")
        if capacity < 1:
            raise ValueError("capacity must be a positive integer")
        duration = max(duration, 1e-9)
        candidate = requested_time
        blockers: set[str] = set()
        relevant = [
            reservation
            for reservation in self.reservations
            if reservation.resource_kind == resource_kind
            and reservation.resource_id == resource_id
        ]

        for _ in range(len(relevant) + 2):
            candidate_end = candidate + duration
            boundaries = {candidate, candidate_end}
            for reservation in relevant:
                if reservation.start_time < candidate_end and reservation.end_time > candidate:
                    boundaries.add(max(candidate, reservation.start_time))
                    boundaries.add(min(candidate_end, reservation.end_time))

            ordered_boundaries = sorted(boundaries)
            blocking_reservations: list[Reservation] = []
            for left, right in zip(ordered_boundaries, ordered_boundaries[1:]):
                if right <= left:
                    continue
                midpoint = (left + right) / 2.0
                active = [
                    reservation
                    for reservation in relevant
                    if reservation.start_time <= midpoint < reservation.end_time
                ]
                if len({reservation.trip_id for reservation in active}) >= capacity:
                    blocking_reservations = active
                    break

            if not blocking_reservations:
                return candidate, tuple(sorted(blockers))
            blockers.update(reservation.trip_id for reservation in blocking_reservations)
            next_candidate = min(
                reservation.end_time
                for reservation in blocking_reservations
                if reservation.end_time > candidate
            )
            candidate = next_candidate

        raise RuntimeError("could not find an available resource interval")

    def reserve(
        self,
        resource_kind: str,
        resource_id: tuple[str, ...],
        trip_id: str,
        start_time: float,
        end_time: float,
        capacity: int = 1,
    ) -> Reservation:
        """Reserve a free half-open interval for a trip."""
        if end_time <= start_time:
            raise ValueError("reservation end_time must follow start_time")
        available_time, _ = self.earliest_available_time(
            resource_kind,
            resource_id,
            start_time,
            end_time - start_time,
            capacity,
        )
        if available_time > start_time + 1e-10:
            raise ValueError("resource interval is already reserved")
        reservation = Reservation(
            resource_kind, resource_id, trip_id, start_time, end_time
        )
        self.reservations.append(reservation)
        self.reservations.sort(
            key=lambda item: (item.start_time, item.resource_kind, item.resource_id)
        )
        return reservation

    def record_hold(self, hold: Hold) -> None:
        """Retain a protected wait and its cause for reporting."""
        self.holds.append(hold)

    def release_expired(self, current_time: float) -> None:
        """Drop reservations whose exclusive end has been reached."""
        self.reservations = [
            reservation
            for reservation in self.reservations
            if reservation.end_time > current_time + 1e-10
        ]

    def remove_trip_reservations(self, trip_ids: set[str]) -> None:
        """Forget reservations and holds belonging to removed train services."""
        if not trip_ids:
            return
        self.reservations = [
            reservation
            for reservation in self.reservations
            if reservation.trip_id not in trip_ids
        ]
        self.holds = [hold for hold in self.holds if hold.trip_id not in trip_ids]

    def reset(self) -> None:
        """Clear analyzed occupancy and protected reservation state."""
        self.intervals = ()
        self.conflicts = ()
        self.reservations.clear()
        self.holds.clear()

    def analyze(
        self,
        timetable: Timetable | Iterable[ScheduledTrip],
        actual_events: Iterable[SimulationEvent],
    ) -> tuple[Conflict, ...]:
        """Analyze observed trip events and retain intervals and conflicts."""
        trips = timetable.trips if hasattr(timetable, "trips") else tuple(timetable)
        events = tuple(actual_events)
        event_times: dict[tuple[str, str, str], float] = {}
        for event in events:
            event_times.setdefault(
                (event.trip_id, event.station_name, event.kind), event.time
            )

        intervals: list[ResourceInterval] = []
        for trip in trips:
            stops = trip.stop_times
            for stop in stops:
                arrival = event_times.get((trip.trip_id, stop.station_name, "arrival"))
                departure = event_times.get((trip.trip_id, stop.station_name, "departure"))
                if arrival is None and departure is None:
                    continue
                start_time = arrival if arrival is not None else departure
                end_time = departure if departure is not None else start_time
                if arrival is not None:
                    end_time = max(end_time, start_time + self.station_dwell_seconds)
                intervals.append(
                    ResourceInterval(
                        "station", (stop.station_name,), trip.trip_id, start_time, end_time
                    )
                )

            for first, second in zip(stops, stops[1:]):
                departure = event_times.get(
                    (trip.trip_id, first.station_name, "departure")
                )
                arrival = event_times.get((trip.trip_id, second.station_name, "arrival"))
                if departure is None or arrival is None:
                    continue
                if arrival < departure:
                    raise ValueError(
                        f"trip {trip.trip_id!r} arrives before departing its block"
                    )
                intervals.append(
                    ResourceInterval(
                        "block",
                        (first.station_name, second.station_name),
                        trip.trip_id,
                        departure,
                        arrival + self.block_clearance_seconds,
                    )
                )

        self.intervals = tuple(intervals)
        self.conflicts = self._find_conflicts(self.intervals)
        return self.conflicts

    def _find_conflicts(
        self, intervals: tuple[ResourceInterval, ...]
    ) -> tuple[Conflict, ...]:
        groups: dict[tuple[str, tuple[str, ...]], list[ResourceInterval]] = {}
        for interval in intervals:
            key = (interval.resource_kind, interval.resource_id)
            groups.setdefault(key, []).append(interval)

        conflicts: list[Conflict] = []
        for (resource_kind, resource_id), resource_intervals in groups.items():
            capacity = 1 if resource_kind == "block" else self.station_capacity
            boundaries = sorted(
                {
                    time
                    for interval in resource_intervals
                    for time in (interval.start_time, interval.end_time)
                }
            )
            windows: list[tuple[float, float, tuple[str, ...]]] = []
            for index, boundary in enumerate(boundaries):
                active = {
                    interval.trip_id
                    for interval in resource_intervals
                    if (
                        interval.start_time == interval.end_time == boundary
                        or interval.start_time <= boundary < interval.end_time
                    )
                }
                if len(active) > capacity:
                    windows.append((boundary, boundary, tuple(sorted(active))))

                if index + 1 == len(boundaries):
                    continue
                next_boundary = boundaries[index + 1]
                if next_boundary <= boundary:
                    continue
                midpoint = (boundary + next_boundary) / 2.0
                active = {
                    interval.trip_id
                    for interval in resource_intervals
                    if interval.start_time <= midpoint < interval.end_time
                }
                if len(active) > capacity:
                    windows.append((boundary, next_boundary, tuple(sorted(active))))

            merged_windows: list[tuple[float, float, tuple[str, ...]]] = []
            for start_time, end_time, trip_ids in sorted(windows):
                if (
                    merged_windows
                    and merged_windows[-1][2] == trip_ids
                    and start_time <= merged_windows[-1][1] + 1e-10
                ):
                    previous_start, previous_end, previous_trips = merged_windows[-1]
                    merged_windows[-1] = (
                        previous_start,
                        max(previous_end, end_time),
                        previous_trips,
                    )
                else:
                    merged_windows.append((start_time, end_time, trip_ids))

            conflicts.extend(
                Conflict(
                    resource_kind=resource_kind,
                    resource_id=resource_id,
                    trip_ids=trip_ids,
                    start_time=start_time,
                    end_time=end_time,
                )
                for start_time, end_time, trip_ids in merged_windows
            )

        return tuple(
            sorted(
                conflicts,
                key=lambda conflict: (
                    conflict.start_time,
                    conflict.resource_kind,
                    conflict.resource_id,
                    conflict.trip_ids,
                ),
            )
        )


__all__ = [
    "BlockManager",
    "BlockPolicy",
    "Conflict",
    "Hold",
    "Reservation",
    "ResourceInterval",
]