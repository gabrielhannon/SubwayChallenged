"""Discrete station-route simulation with acceleration-limited train movement."""

from dataclasses import dataclass, field
import math

from .blocks import BlockManager, BlockPolicy, Hold
from .timetable import ScheduledTrip, SimulationEvent, Timetable


def _require_finite(name: str, value: float) -> None:
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")


@dataclass(frozen=True)
class Station:
    """A named point on the two-dimensional route map, in metres."""

    name: str
    x: float
    y: float

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("station name must not be empty")
        _require_finite("station x", self.x)
        _require_finite("station y", self.y)


@dataclass(frozen=True)
class Route:
    """An ordered sequence of stations joined by straight track segments."""

    name: str
    station_names: tuple[str, ...]

    def __post_init__(self) -> None:
        if not self.name or not self.name.strip():
            raise ValueError("route name must not be empty")
        if len(self.station_names) < 2:
            raise ValueError("a route must include at least two stations")
        if len(set(self.station_names)) != len(self.station_names):
            raise ValueError("a route must not visit the same station more than once")


@dataclass(frozen=True)
class TrackPair:
    """Two parallel tracks connecting the same stations in opposite directions."""

    station_names: tuple[str, str]

    def __post_init__(self) -> None:
        if len(self.station_names) != 2 or self.station_names[0] == self.station_names[1]:
            raise ValueError("a track pair must connect two different stations")

    @property
    def directions(self) -> tuple[tuple[str, str], tuple[str, str]]:
        """Return the station order for each of the two opposite-direction tracks."""
        first, second = self.station_names
        return (first, second), (second, first)


@dataclass
class Train:
    """An active train moving along an ordered route with linear acceleration."""

    name: str
    route_name: str
    speed: float
    acceleration: float
    braking: float
    dwell_time: float
    direction: str
    station_index: int
    x: float
    y: float
    dwell_remaining: float = 0.0
    current_speed: float = 0.0
    trip_id: str = ""
    protected_departure_time: float | None = None
    reserved_block: tuple[str, str] | None = None
    departure_recorded: bool = False
    protected_departures: dict[int, float] = field(default_factory=dict)


@dataclass
class DispatchQueue:
    """A repeated service dispatching trains at a fixed simulation-time interval."""

    name: str
    route_name: str
    interval: float
    speed: float
    acceleration: float
    braking: float
    dwell_time: float
    direction: str
    next_departure_time: float


@dataclass(frozen=True)
class _ProtectedSegment:
    source_index: int
    source_name: str
    target_name: str
    departure_time: float
    arrival_time: float
    block_end_time: float


@dataclass(frozen=True)
class _ProtectedRoutePlan:
    segments: tuple[_ProtectedSegment, ...]
    departures: dict[int, float]
    station_intervals: dict[int, tuple[float, float]]
    holds: tuple[Hold, ...]


class Simulation:
    """Manage routes, train motion, timetable events, and optional block safety.

    Coordinates are metres; speed, acceleration, braking, and time use m/s,
    m/s², and seconds. Trains accelerate linearly up to their speed limit and
    brake to a full stop at each station. A train dwells at intermediate
    stations and disappears at the terminal opposite its selected origin.
    """

    def __init__(self) -> None:
        self.stations: dict[str, Station] = {}
        self.tracks: dict[tuple[str, str], TrackPair] = {}
        self.routes: dict[str, Route] = {}
        self.trains: dict[str, Train] = {}
        self.dispatch_queues: dict[str, DispatchQueue] = {}
        self.scheduled_trips: dict[str, ScheduledTrip] = {}
        self.events: list[SimulationEvent] = []
        self._dispatched_scheduled_trip_ids: set[str] = set()
        self.block_policy = BlockPolicy.PERMISSIVE
        self.block_manager = BlockManager()
        self.time = 0.0
        self.completed_trains = 0
        self._train_specs: dict[str, tuple[str, float, float, float, float, str]] = {}
        self._next_train_number = 1
        self._next_queue_number = 1

    def set_block_policy(
        self,
        policy: BlockPolicy | str,
        block_manager: BlockManager | None = None,
    ) -> None:
        """Select conflict handling before dispatching trains for a run."""
        try:
            policy = BlockPolicy(policy)
        except ValueError as error:
            raise ValueError("block policy must be 'permissive' or 'protected'") from error
        if self.trains:
            raise ValueError("block policy must be selected before dispatching trains")
        if block_manager is not None:
            self.block_manager = block_manager
        self.block_manager.reset()
        self.block_policy = policy

    def add_station(self, name: str, x: float, y: float) -> Station:
        """Add and return a station, rejecting duplicate names."""
        if name in self.stations:
            raise ValueError(f"station {name!r} already exists")
        station = Station(name, x, y)
        self.stations[name] = station
        return station

    @staticmethod
    def _track_key(first_station: str, second_station: str) -> tuple[str, str]:
        return tuple(sorted((first_station, second_station)))

    def add_track(self, first_station: str, second_station: str) -> TrackPair:
        """Add a bidirectional, two-track connection between existing stations."""
        if first_station not in self.stations or second_station not in self.stations:
            unknown = [
                name for name in (first_station, second_station) if name not in self.stations
            ]
            raise ValueError(f"track references unknown station(s): {', '.join(unknown)}")
        key = self._track_key(first_station, second_station)
        if key[0] == key[1]:
            raise ValueError("a track pair must connect two different stations")
        first = self.stations[first_station]
        second = self.stations[second_station]
        if first.x == second.x and first.y == second.y:
            raise ValueError("track endpoints must have different coordinates")
        if key in self.tracks:
            raise ValueError(f"track between {key[0]!r} and {key[1]!r} already exists")
        track = TrackPair(key)
        self.tracks[key] = track
        return track

    def has_track(self, first_station: str, second_station: str) -> bool:
        """Return whether the two stations have a track pair between them."""
        return self._track_key(first_station, second_station) in self.tracks

    def remove_track(self, first_station: str, second_station: str) -> TrackPair:
        """Remove a track pair and all route/service definitions that use it."""
        key = self._track_key(first_station, second_station)
        try:
            track = self.tracks.pop(key)
        except KeyError as error:
            raise ValueError(f"track between {key[0]!r} and {key[1]!r} does not exist") from error
        affected_routes = {
            name
            for name, route in self.routes.items()
            if any(
                self._track_key(first, second) == key
                for first, second in zip(route.station_names, route.station_names[1:])
            )
        }
        self._remove_routes(affected_routes)
        return track

    def remove_station(self, name: str) -> Station:
        """Remove a station and its incident tracks and dependent routes/services."""
        try:
            station = self.stations.pop(name)
        except KeyError as error:
            raise ValueError(f"station {name!r} does not exist") from error
        self.tracks = {
            key: track for key, track in self.tracks.items() if name not in key
        }
        affected_routes = {
            route_name
            for route_name, route in self.routes.items()
            if name in route.station_names
        }
        self._remove_routes(affected_routes)
        return station

    def remove_route(self, name: str) -> Route:
        """Clear a route and its active/resettable train services, preserving the network."""
        try:
            route = self.routes.pop(name)
        except KeyError as error:
            raise ValueError(f"route {name!r} does not exist") from error
        self._remove_route_services({name})
        return route

    def _remove_routes(self, route_names: set[str]) -> None:
        for name in route_names:
            self.routes.pop(name, None)
        self._remove_route_services(route_names)

    def _remove_route_services(self, route_names: set[str]) -> None:
        if not route_names:
            return
        removed_trip_ids = {
            train.trip_id
            for train in self.trains.values()
            if train.route_name in route_names
        }
        removed_trip_ids.update(
            name for name, spec in self._train_specs.items() if spec[0] in route_names
        )
        removed_trip_ids.update(
            trip_id
            for trip_id, trip in self.scheduled_trips.items()
            if trip.route_name in route_names
        )
        self.dispatch_queues = {
            name: queue
            for name, queue in self.dispatch_queues.items()
            if queue.route_name not in route_names
        }
        self.trains = {
            name: train
            for name, train in self.trains.items()
            if train.route_name not in route_names
        }
        self.scheduled_trips = {
            trip_id: trip
            for trip_id, trip in self.scheduled_trips.items()
            if trip.route_name not in route_names
        }
        self._dispatched_scheduled_trip_ids.difference_update(removed_trip_ids)
        self._train_specs = {
            name: spec
            for name, spec in self._train_specs.items()
            if spec[0] not in route_names
        }
        self.block_manager.remove_trip_reservations(removed_trip_ids)

    def add_route(self, name: str, station_names: tuple[str, ...]) -> Route:
        """Add a route using existing stations in travel order."""
        if name in self.routes:
            raise ValueError(f"route {name!r} already exists")
        route = Route(name, tuple(station_names))
        unknown = [station for station in route.station_names if station not in self.stations]
        if unknown:
            raise ValueError(f"route references unknown station(s): {', '.join(unknown)}")
        for first_name, second_name in zip(route.station_names, route.station_names[1:]):
            key = self._track_key(first_name, second_name)
            if key not in self.tracks:
                raise ValueError(
                    f"route segment {first_name!r} to {second_name!r} has no track connection"
                )
            first = self.stations[first_name]
            second = self.stations[second_name]
            if first.x == second.x and first.y == second.y:
                raise ValueError("consecutive stations must have different coordinates")
        self.routes[name] = route
        return route

    def dispatch_train(
        self,
        route_name: str,
        speed: float,
        dwell_time: float = 15.0,
        name: str | None = None,
        direction: str = "forward",
        acceleration: float = 0.8,
        braking: float = 1.0,
    ) -> Train:
        """Create a train at either route terminal and return its state.

        ``speed`` is the maximum speed in m/s; acceleration and braking are
        positive magnitudes in m/s². ``forward`` follows the saved station
        order from first to last; ``reverse`` follows it from last to first.
        """
        return self._create_train(
            route_name,
            speed,
            acceleration,
            braking,
            dwell_time,
            direction,
            name,
            remember=True,
        )

    def add_timetable(self, timetable: Timetable) -> None:
        """Add trips after validating route order and dispatch-time feasibility."""
        additions: dict[str, ScheduledTrip] = {}
        for trip in timetable.trips:
            if trip.route_name not in self.routes:
                raise ValueError(f"route {trip.route_name!r} does not exist")
            trip.validate_route(self.routes[trip.route_name].station_names)
            if trip.departure_time < self.time - 1e-10:
                raise ValueError("scheduled departure_time precedes the current simulation time")
            if (
                trip.trip_id in self.scheduled_trips
                or trip.trip_id in self._train_specs
                or trip.trip_id in self.trains
                or trip.trip_id in additions
            ):
                raise ValueError(f"trip ID {trip.trip_id!r} is already in use")
            additions[trip.trip_id] = trip
        self.scheduled_trips.update(additions)

    def schedule_trip(self, trip: ScheduledTrip) -> None:
        """Add one scheduled trip to be dispatched at its planned time."""
        self.add_timetable(Timetable((trip,)))

    def _create_train(
        self,
        route_name: str,
        speed: float,
        acceleration: float,
        braking: float,
        dwell_time: float,
        direction: str,
        name: str | None,
        remember: bool,
        trip_id: str | None = None,
    ) -> Train:
        if route_name not in self.routes:
            raise ValueError(f"route {route_name!r} does not exist")
        if direction not in {"forward", "reverse"}:
            raise ValueError("direction must be 'forward' or 'reverse'")
        for field, value in (
            ("speed", speed),
            ("acceleration", acceleration),
            ("braking", braking),
            ("dwell_time", dwell_time),
        ):
            _require_finite(field, value)
        if speed <= 0.0:
            raise ValueError("speed must be greater than zero")
        if acceleration <= 0.0:
            raise ValueError("acceleration must be greater than zero")
        if braking <= 0.0:
            raise ValueError("braking must be greater than zero")
        if dwell_time < 0.0:
            raise ValueError("dwell_time must not be negative")

        if name is None:
            while (
                f"Train {self._next_train_number}" in self._train_specs
                or f"Train {self._next_train_number}" in self.trains
                or f"Train {self._next_train_number}" in self.scheduled_trips
            ):
                self._next_train_number += 1
            name = f"Train {self._next_train_number}"
            self._next_train_number += 1
        if not name or not name.strip():
            raise ValueError("train name must not be empty")
        if name in self._train_specs or name in self.trains:
            raise ValueError(f"train {name!r} has already been dispatched")
        if name in self.scheduled_trips and name != trip_id:
            raise ValueError(f"train name {name!r} is reserved for a scheduled trip")

        spec = (route_name, speed, acceleration, braking, dwell_time, direction)
        if remember:
            self._train_specs[name] = spec
        train = self._make_train(name, spec, trip_id)
        self.trains[name] = train
        if self.block_policy is BlockPolicy.PROTECTED:
            self._reserve_protected_route(train, self.time)
            self._record_departure_if_due(train, self.time)
        else:
            self._record_departure_event(train, self.time)
        return train

    def start_dispatch_queue(
        self,
        route_name: str,
        interval: float,
        speed: float,
        dwell_time: float = 15.0,
        direction: str = "forward",
        acceleration: float = 0.8,
        braking: float = 1.0,
        name: str | None = None,
    ) -> DispatchQueue:
        """Start a repeating terminal dispatch, with the first train now."""
        _require_finite("interval", interval)
        if interval <= 0.0:
            raise ValueError("interval must be greater than zero")
        if route_name not in self.routes:
            raise ValueError(f"route {route_name!r} does not exist")
        if name is None:
            while f"Dispatch queue {self._next_queue_number}" in self.dispatch_queues:
                self._next_queue_number += 1
            name = f"Dispatch queue {self._next_queue_number}"
            self._next_queue_number += 1
        if not name or not name.strip():
            raise ValueError("queue name must not be empty")
        if name in self.dispatch_queues:
            raise ValueError(f"dispatch queue {name!r} already exists")

        queue = DispatchQueue(
            name=name,
            route_name=route_name,
            interval=interval,
            speed=speed,
            acceleration=acceleration,
            braking=braking,
            dwell_time=dwell_time,
            direction=direction,
            next_departure_time=self.time + interval,
        )
        self._create_train(
            route_name,
            speed,
            acceleration,
            braking,
            dwell_time,
            direction,
            None,
            remember=False,
        )
        self.dispatch_queues[name] = queue
        return queue

    def stop_dispatch_queue(self, name: str) -> DispatchQueue:
        """Stop future departures while leaving already-dispatched trains active."""
        try:
            return self.dispatch_queues.pop(name)
        except KeyError as error:
            raise ValueError(f"dispatch queue {name!r} does not exist") from error

    def _make_train(
        self,
        name: str,
        spec: tuple[str, float, float, float, float, str],
        trip_id: str | None = None,
    ) -> Train:
        route_name, speed, acceleration, braking, dwell_time, direction = spec
        route = self.routes[route_name]
        station_index = 0 if direction == "forward" else len(route.station_names) - 1
        origin = self.stations[route.station_names[station_index]]
        return Train(
            name=name,
            route_name=route_name,
            speed=speed,
            acceleration=acceleration,
            braking=braking,
            dwell_time=dwell_time,
            direction=direction,
            station_index=station_index,
            x=origin.x,
            y=origin.y,
            trip_id=name if trip_id is None else trip_id,
        )

    def step(self, seconds: float = 1.0) -> None:
        """Advance trains and dispatch queues by a positive simulated duration."""
        _require_finite("seconds", seconds)
        if seconds <= 0:
            raise ValueError("seconds must be greater than zero")

        end_time = self.time + seconds
        while True:
            self._dispatch_due_queues()
            self._dispatch_due_scheduled_trips()
            remaining = end_time - self.time
            if remaining <= 1e-10:
                self.time = end_time
                self.block_manager.release_expired(self.time)
                break

            dispatch_times = [
                queue.next_departure_time for queue in self.dispatch_queues.values()
            ]
            dispatch_times.extend(
                trip.departure_time
                for trip_id, trip in self.scheduled_trips.items()
                if trip_id not in self._dispatched_scheduled_trip_ids
            )
            next_departure = min(dispatch_times, default=end_time)
            duration = min(remaining, max(0.0, next_departure - self.time))
            if duration <= 1e-10:
                continue

            completed: list[str] = []
            for name, train in tuple(self.trains.items()):
                self._advance_train(train, duration, completed, name, self.time)
            self.time += duration
            self.block_manager.release_expired(self.time)
            for name in completed:
                if name in self.trains:
                    del self.trains[name]
                    self.completed_trains += 1
        self.events.sort(key=lambda event: event.time)

    def _dispatch_due_queues(self) -> None:
        for queue in self.dispatch_queues.values():
            while queue.next_departure_time <= self.time + 1e-10:
                self._create_train(
                    queue.route_name,
                    queue.speed,
                    queue.acceleration,
                    queue.braking,
                    queue.dwell_time,
                    queue.direction,
                    None,
                    remember=False,
                )
                queue.next_departure_time += queue.interval

    def _dispatch_due_scheduled_trips(self) -> None:
        due_trips = sorted(
            (
                trip
                for trip_id, trip in self.scheduled_trips.items()
                if trip_id not in self._dispatched_scheduled_trip_ids
                and trip.departure_time <= self.time + 1e-10
            ),
            key=lambda trip: (trip.departure_time, trip.trip_id),
        )
        for trip in due_trips:
            self._create_train(
                trip.route_name,
                trip.speed,
                trip.acceleration,
                trip.braking,
                trip.dwell_time,
                trip.direction,
                trip.trip_id,
                remember=False,
                trip_id=trip.trip_id,
            )
            self._dispatched_scheduled_trip_ids.add(trip.trip_id)

    def _record_event(
        self, trip_id: str, station_name: str, kind: str, event_time: float
    ) -> None:
        self.events.append(SimulationEvent(trip_id, station_name, kind, event_time))

    def _record_departure_event(self, train: Train, event_time: float) -> None:
        route = self.routes[train.route_name]
        self._record_event(
            train.trip_id,
            route.station_names[train.station_index],
            "departure",
            event_time,
        )
        train.departure_recorded = True

    def _record_departure_if_due(self, train: Train, current_time: float) -> None:
        departure_time = train.protected_departure_time
        if (
            not train.departure_recorded
            and departure_time is not None
            and departure_time <= current_time + 1e-10
        ):
            self._record_departure_event(train, departure_time)

    def _segment_travel_time(self, train: Train, distance: float) -> float:
        if distance <= 1e-10:
            return 0.0
        peak_speed = math.sqrt(
            2.0 * distance * train.acceleration * train.braking
            / (train.acceleration + train.braking)
        )
        if peak_speed <= train.speed:
            return peak_speed / train.acceleration + peak_speed / train.braking
        acceleration_distance = train.speed**2 / (2.0 * train.acceleration)
        braking_distance = train.speed**2 / (2.0 * train.braking)
        cruise_distance = distance - acceleration_distance - braking_distance
        return (
            train.speed / train.acceleration
            + train.speed / train.braking
            + cruise_distance / train.speed
        )

    def _reserve_protected_route(self, train: Train, requested_time: float) -> None:
        route = self.routes[train.route_name]
        direction_step = 1 if train.direction == "forward" else -1
        manager = self.block_manager
        destination_index = (
            0 if train.direction == "reverse" else len(route.station_names) - 1
        )
        clearance = manager.block_clearance_seconds
        origin_station_duration = max(clearance, 1e-9)

        def plan_from(source_index: int, earliest_departure: float) -> _ProtectedRoutePlan:
            next_index = source_index + direction_step
            source_name = route.station_names[source_index]
            target_name = route.station_names[next_index]
            target = self.stations[target_name]
            source = self.stations[source_name]
            distance = math.hypot(target.x - source.x, target.y - source.y)
            travel_time = self._segment_travel_time(train, distance)
            block_key = (source_name, target_name)
            block_duration = max(travel_time + clearance, 1e-9)
            candidate = earliest_departure
            causes: dict[tuple[str, tuple[str, ...]], set[str]] = {}

            for _ in range(len(manager.reservations) * 2 + 4):
                previous_candidate = candidate
                available_block_time, block_blockers = manager.earliest_available_time(
                    "block", block_key, candidate, block_duration
                )
                if available_block_time > candidate + 1e-10:
                    causes.setdefault(("block", block_key), set()).update(
                        block_blockers
                    )
                    candidate = available_block_time

                if source_index == train.station_index:
                    available_source_time, source_blockers = (
                        manager.earliest_available_time(
                            "station",
                            (source_name,),
                            candidate,
                            origin_station_duration,
                            manager.station_capacity,
                        )
                    )
                    if available_source_time > candidate + 1e-10:
                        causes.setdefault(("station", (source_name,)), set()).update(
                            source_blockers
                        )
                        candidate = available_source_time

                arrival_time = candidate + travel_time
                if next_index == destination_index:
                    downstream = None
                    station_end_time = arrival_time + max(
                        manager.station_dwell_seconds + clearance, 1e-9
                    )
                else:
                    downstream = plan_from(
                        next_index, arrival_time + train.dwell_time
                    )
                    next_departure_time = downstream.departures[next_index]
                    station_end_time = max(
                        next_departure_time + clearance,
                        arrival_time + manager.station_dwell_seconds + clearance,
                        arrival_time + 1e-9,
                    )

                available_station_time, station_blockers = (
                    manager.earliest_available_time(
                        "station",
                        (target_name,),
                        arrival_time,
                        station_end_time - arrival_time,
                        manager.station_capacity,
                    )
                )
                if available_station_time > arrival_time + 1e-10:
                    causes.setdefault(("station", (target_name,)), set()).update(
                        station_blockers
                    )
                    candidate += available_station_time - arrival_time

                if candidate <= previous_candidate + 1e-10:
                    local_holds = tuple(
                        Hold(
                            trip_id=train.trip_id,
                            resource_kind=resource_kind,
                            resource_id=resource_id,
                            blocking_trip_ids=tuple(sorted(blocking_trip_ids)),
                            start_time=earliest_departure,
                            end_time=candidate,
                            hold_duration=candidate - earliest_departure,
                            affected_stop=source_name,
                        )
                        for (resource_kind, resource_id), blocking_trip_ids in causes.items()
                    ) if candidate > earliest_departure + 1e-10 else ()
                    segment = _ProtectedSegment(
                        source_index=source_index,
                        source_name=source_name,
                        target_name=target_name,
                        departure_time=candidate,
                        arrival_time=arrival_time,
                        block_end_time=candidate + block_duration,
                    )
                    segments = [segment]
                    departures = {source_index: candidate}
                    station_intervals = {
                        next_index: (arrival_time, station_end_time)
                    }
                    holds = list(local_holds)
                    if downstream is not None:
                        segments.extend(downstream.segments)
                        departures.update(downstream.departures)
                        station_intervals.update(downstream.station_intervals)
                        holds.extend(downstream.holds)
                    if source_index == train.station_index:
                        station_intervals[source_index] = (
                            candidate,
                            candidate + origin_station_duration,
                        )
                    return _ProtectedRoutePlan(
                        tuple(segments), departures, station_intervals, tuple(holds)
                    )

            raise RuntimeError("could not plan protected occupancy for the route")

        plan = plan_from(train.station_index, requested_time)
        previous_reservations = list(manager.reservations)
        try:
            for segment in plan.segments:
                manager.reserve(
                    "block",
                    (segment.source_name, segment.target_name),
                    train.trip_id,
                    segment.departure_time,
                    segment.block_end_time,
                )
            for station_index, (start_time, end_time) in plan.station_intervals.items():
                manager.reserve(
                    "station",
                    (route.station_names[station_index],),
                    train.trip_id,
                    start_time,
                    end_time,
                    manager.station_capacity,
                )
        except ValueError:
            manager.reservations = previous_reservations
            raise

        train.protected_departures = plan.departures
        train.protected_departure_time = plan.departures[train.station_index]
        train.reserved_block = (
            route.station_names[train.station_index],
            route.station_names[train.station_index + direction_step],
        )
        for hold in plan.holds:
            manager.record_hold(hold)

    def _advance_train(
        self,
        train: Train,
        seconds: float,
        completed: list[str],
        name: str,
        start_time: float,
    ) -> None:
        route = self.routes[train.route_name]
        remaining = seconds
        elapsed_time = 0.0
        while remaining > 1e-10:
            if train.dwell_remaining > 0.0:
                elapsed = min(remaining, train.dwell_remaining)
                train.dwell_remaining -= elapsed
                remaining -= elapsed
                elapsed_time += elapsed
                if train.dwell_remaining <= 1e-10:
                    train.dwell_remaining = 0.0
                    current_time = start_time + elapsed_time
                    if self.block_policy is BlockPolicy.PROTECTED:
                        self._record_departure_if_due(train, current_time)
                    else:
                        self._record_departure_event(train, current_time)
                if remaining <= 1e-10 or train.dwell_remaining > 0.0:
                    break

            if not train.departure_recorded:
                current_time = start_time + elapsed_time
                if self.block_policy is BlockPolicy.PROTECTED:
                    if train.reserved_block is None:
                        self._reserve_protected_route(train, current_time)
                    departure_time = train.protected_departure_time
                    if departure_time is not None and departure_time > current_time + 1e-10:
                        wait = min(remaining, departure_time - current_time)
                        remaining -= wait
                        elapsed_time += wait
                        current_time += wait
                        if remaining <= 1e-10:
                            self._record_departure_if_due(train, current_time)
                            break
                        continue
                    self._record_departure_if_due(train, current_time)
                else:
                    self._record_departure_event(train, current_time)

            direction_step = 1 if train.direction == "forward" else -1
            next_index = train.station_index + direction_step
            destination_index = (
                0 if train.direction == "reverse" else len(route.station_names) - 1
            )
            target = self.stations[route.station_names[next_index]]
            dx = target.x - train.x
            dy = target.y - train.y
            distance = math.hypot(dx, dy)
            if distance <= 1e-10:
                if self._arrive_at_station(
                    train, target, next_index, destination_index,
                    start_time + elapsed_time, completed, name,
                ):
                    return
                continue

            speed = train.current_speed
            braking_distance = speed * speed / (2.0 * train.braking)
            reaching_station = braking_distance >= distance - 1e-10
            if reaching_station:
                end_speed = math.sqrt(
                    max(0.0, speed * speed - 2.0 * train.braking * distance)
                )
                duration = (speed - end_speed) / train.braking
                if duration <= remaining + 1e-10:
                    duration = min(duration, remaining)
                    remaining -= duration
                    elapsed_time += duration
                    if self._arrive_at_station(
                        train, target, next_index, destination_index,
                        start_time + elapsed_time, completed, name,
                    ):
                        return
                    continue
                duration = remaining
                next_speed = max(0.0, speed - train.braking * duration)
                distance_moved = (speed + next_speed) * duration / 2.0
            elif speed < train.speed - 1e-10:
                quadratic_a = (
                    train.acceleration / 2.0
                    + train.acceleration**2 / (2.0 * train.braking)
                )
                quadratic_b = speed * (1.0 + train.acceleration / train.braking)
                quadratic_c = braking_distance - distance
                discriminant = max(
                    0.0,
                    quadratic_b**2 - 4.0 * quadratic_a * quadratic_c,
                )
                time_to_braking = (
                    -quadratic_b + math.sqrt(discriminant)
                ) / (2.0 * quadratic_a)
                time_to_maximum = (train.speed - speed) / train.acceleration
                duration = min(remaining, time_to_braking, time_to_maximum)
                if duration <= 1e-10:
                    continue
                next_speed = min(
                    train.speed, speed + train.acceleration * duration
                )
                distance_moved = (speed + next_speed) * duration / 2.0
            else:
                time_to_braking = (distance - braking_distance) / speed
                duration = min(remaining, time_to_braking)
                if duration <= 1e-10:
                    continue
                next_speed = speed
                distance_moved = speed * duration

            distance_moved = min(distance, distance_moved)
            train.x += dx / distance * distance_moved
            train.y += dy / distance * distance_moved
            train.current_speed = next_speed
            remaining -= duration
            elapsed_time += duration
            if distance_moved >= distance - 1e-10:
                if self._arrive_at_station(
                    train, target, next_index, destination_index,
                    start_time + elapsed_time, completed, name,
                ):
                    return

    def _arrive_at_station(
        self,
        train: Train,
        station: Station,
        station_index: int,
        destination_index: int,
        event_time: float,
        completed: list[str],
        train_name: str,
    ) -> bool:
        route = self.routes[train.route_name]
        train.x = station.x
        train.y = station.y
        train.current_speed = 0.0
        train.station_index = station_index
        train.protected_departure_time = None
        train.reserved_block = None
        train.departure_recorded = False
        self._record_event(train.trip_id, station.name, "arrival", event_time)
        if station_index == destination_index:
            completed.append(train_name)
            return True
        train.dwell_remaining = train.dwell_time
        if self.block_policy is BlockPolicy.PROTECTED:
            train.protected_departure_time = train.protected_departures.get(
                station_index
            )
            direction_step = 1 if train.direction == "forward" else -1
            train.reserved_block = (
                route.station_names[station_index],
                route.station_names[station_index + direction_step],
            )
            self._record_departure_if_due(train, event_time)
        elif train.dwell_remaining <= 1e-10:
            train.dwell_remaining = 0.0
            self._record_departure_event(train, event_time)
        return False

    def reset(self) -> None:
        """Reset time and replay manual, queued, and scheduled departures."""
        self.time = 0.0
        self.completed_trains = 0
        self.events.clear()
        self.block_manager.reset()
        self._dispatched_scheduled_trip_ids.clear()
        self.trains = {
            name: self._make_train(name, spec)
            for name, spec in self._train_specs.items()
        }
        for train in self.trains.values():
            if self.block_policy is BlockPolicy.PROTECTED:
                self._reserve_protected_route(train, self.time)
                self._record_departure_if_due(train, self.time)
            else:
                self._record_departure_event(train, self.time)
        for queue in self.dispatch_queues.values():
            queue.next_departure_time = queue.interval
            self._create_train(
                queue.route_name,
                queue.speed,
                queue.acceleration,
                queue.braking,
                queue.dwell_time,
                queue.direction,
                None,
                remember=False,
            )
        self._dispatch_due_scheduled_trips()

    def clear_trains(self) -> None:
        """Remove trains, queues, schedules, and events without changing routes."""
        self.trains.clear()
        self._train_specs.clear()
        self.dispatch_queues.clear()
        self.scheduled_trips.clear()
        self._dispatched_scheduled_trip_ids.clear()
        self.events.clear()
        self.block_manager.reset()
        self.completed_trains = 0
        self.time = 0.0