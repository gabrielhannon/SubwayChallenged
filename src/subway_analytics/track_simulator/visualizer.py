"""Tkinter track builder and viewer for the station-route simulation."""

import math
import time
from pathlib import Path

from .blocks import BlockManager, BlockPolicy
from .sample_network import add_branching_sample_network
from .simulation import Simulation, Train
from .timetable import Timetable, TimetableEvaluation, TimetableEvaluator

try:
    import tkinter as tk
    from tkinter import filedialog, ttk
except ImportError as error:  # Tk is optional on some Python installations.
    tk = None
    filedialog = None
    ttk = None
    _tkinter_import_error = error
else:
    _tkinter_import_error = None


GRID_SPACING_PIXELS = 40
GRID_SPACING_METRES = 400.0
PIXELS_PER_METRE = 0.1
TRACK_OFFSET_PIXELS = 3.5


def _prepare_timetable_run(
    simulation: Simulation,
    timetable: Timetable,
    policy: BlockPolicy | str,
    station_capacity: int = 1,
    station_dwell_seconds: float = 0.0,
    block_clearance_seconds: float = 0.0,
) -> BlockManager:
    """Prepare a clean model run after validating its routes and policy."""
    for trip in timetable.trips:
        if trip.route_name not in simulation.routes:
            raise ValueError(f"route {trip.route_name!r} does not exist")
        trip.validate_route(simulation.routes[trip.route_name].station_names)
    manager = BlockManager(
        station_capacity=station_capacity,
        station_dwell_seconds=station_dwell_seconds,
        block_clearance_seconds=block_clearance_seconds,
    )
    policy = BlockPolicy(policy)
    simulation.clear_trains()
    simulation.set_block_policy(policy, manager)
    simulation.add_timetable(timetable)
    return manager


def _evaluate_timetable_run(
    simulation: Simulation, timetable: Timetable
) -> TimetableEvaluation:
    """Evaluate actual station events and occupancy for a timetable run."""
    conflicts = simulation.block_manager.analyze(timetable, simulation.events)
    return TimetableEvaluator.evaluate(
        timetable,
        simulation.events,
        conflicts,
        simulation.block_manager.holds,
    )


def _format_timetable_report(
    report: TimetableEvaluation,
    policy: BlockPolicy | str,
    simulation_time: float,
    complete: bool,
) -> str:
    """Format the model report as concise plain text for the Tk panel."""
    policy = BlockPolicy(policy)
    state = "complete" if complete else "in progress"
    lines = [f"{policy.value.title()} run — {state} at t={simulation_time:.1f} s"]
    lines.append("Schedule adherence:")
    for delay in report.delays:
        planned = f"planned {delay.planned_time:.1f} s"
        if delay.actual_time is None:
            actual = "actual pending"
        else:
            actual = (
                f"actual {delay.actual_time:.1f} s, "
                f"delay {delay.delay_seconds:+.1f} s"
            )
        lines.append(
            f"  {delay.trip_id} — {delay.station_name} {delay.kind}: {planned}; {actual}"
        )

    if report.conflicts:
        lines.append("Resource conflicts:")
        for conflict in report.conflicts:
            resource = " → ".join(conflict.resource_id)
            lines.append(
                f"  {conflict.resource_kind} {resource}: "
                f"{', '.join(conflict.trip_ids)} from {conflict.start_time:.1f} "
                f"to {conflict.end_time:.1f} s"
            )
    else:
        lines.append("No resource conflicts observed.")

    for hold in report.holds:
        resource = " → ".join(hold.resource_id)
        blockers = ", ".join(hold.blocking_trip_ids) or "capacity unavailable"
        lines.append(
            f"Hold: {hold.trip_id} at {hold.affected_stop} for "
            f"{hold.hold_duration:.1f} s; {hold.resource_kind} {resource} "
            f"held by {blockers}."
        )
    for advisory in report.advisories:
        lines.append(
            f"Advisory: shift {advisory.trip_id}'s departure at "
            f"{advisory.station_name} by at least "
            f"{advisory.recommended_shift_seconds:.1f} s upstream."
        )
    return "\n".join(lines)


def snap_canvas_position(x: float, y: float) -> tuple[float, float]:
    """Snap canvas pixel coordinates to the station placement grid in metres."""
    return (
        round(x / GRID_SPACING_PIXELS) * GRID_SPACING_METRES,
        round(y / GRID_SPACING_PIXELS) * GRID_SPACING_METRES,
    )


def _train_canvas_pose(
    simulation: Simulation, train: Train, pixels_per_metre: float = PIXELS_PER_METRE
) -> tuple[float, float, float, float]:
    """Return the train's lane-centered canvas position and route heading."""
    route = simulation.routes[train.route_name]
    direction_step = 1 if train.direction == "forward" else -1
    next_index = train.station_index + direction_step
    start = simulation.stations[route.station_names[train.station_index]]
    end = simulation.stations[route.station_names[next_index]]
    dx = end.x - start.x
    dy = end.y - start.y
    length = math.hypot(dx, dy)
    heading_x = dx / length
    heading_y = dy / length
    x = train.x * pixels_per_metre - heading_y * TRACK_OFFSET_PIXELS
    y = train.y * pixels_per_metre + heading_x * TRACK_OFFSET_PIXELS
    return x, y, heading_x, heading_y


class TrackSimulatorVisualizer:
    """Build ordered 2D routes and observe acceleration-limited trains."""

    PIXELS_PER_METRE = 0.1
    TRACK_HIT_TOLERANCE = 12.0
    EDIT_MODE_LABELS = {
        "stations": "Add stations",
        "tracks": "Connect tracks",
        "routes": "Build route order",
        "erase": "Erase station or track",
    }
    ROUTE_COLORS = ("#247ba0", "#e76f51", "#6a994e", "#8854a0", "#d4a017")

    def __init__(self, root=None) -> None:
        if tk is None:
            raise RuntimeError(
                "Tkinter is not available in this Python installation. "
                "Install a Python build that includes Tcl/Tk."
            ) from _tkinter_import_error

        self.root = root or tk.Tk()
        self.root.title("Subway track builder and simulator")
        self.root.geometry("1200x900")
        self.root.minsize(1000, 780)

        self.simulation = Simulation()
        self.active_edit_mode = "stations"
        self.building_route_name: str | None = None
        self.pending_track_station: str | None = None
        self.pending_route_stations: list[str] = []
        self.running = False
        self.last_wall_time = time.monotonic()
        self.edit_mode_var = tk.StringVar(value=self.active_edit_mode)
        self.current_mode_var = tk.StringVar(value="Current step: Add stations")
        self.route_var = tk.StringVar()
        self.direction_var = tk.StringVar(value="forward")
        self.speed_var = tk.StringVar(value="22")
        self.acceleration_var = tk.StringVar(value="0.8")
        self.braking_var = tk.StringVar(value="1.0")
        self.dwell_var = tk.StringVar(value="20")
        self.dispatch_interval_var = tk.StringVar(value="180")
        self.clock_rate_var = tk.StringVar(value="1")
        self.step_seconds_var = tk.StringVar(value="1")
        self.block_policy_var = tk.StringVar(value=BlockPolicy.PERMISSIVE.value)
        self.station_capacity_var = tk.StringVar(value="1")
        self.station_dwell_minimum_var = tk.StringVar(value="0")
        self.block_clearance_var = tk.StringVar(value="0")
        self.timetable_label_var = tk.StringVar(value="No timetable loaded")
        self.loaded_timetable: Timetable | None = None
        self.active_timetable: Timetable | None = None
        self.timetable_path: Path | None = None
        self.timetable_run_active = False
        self.timetable_report: TimetableEvaluation | None = None
        self.active_queue_names: set[str] = set()
        self.status_var = tk.StringVar(value="Add stations on grid intersections to begin.")

        self._build_widgets()
        self.root.protocol("WM_DELETE_WINDOW", self._close)
        self.root.after(30, self._tick)
        self._render()

    def _build_widgets(self) -> None:
        workspace = ttk.Frame(self.root, padding=10)
        workspace.pack(fill="both", expand=True)

        controls = ttk.Frame(workspace, width=300)
        controls.pack(side="left", fill="y")
        controls.pack_propagate(False)

        builder = ttk.LabelFrame(controls, text="Network editor", padding=8)
        builder.pack(fill="x", pady=(0, 8))
        edit_modes = (
            ("stations", "1. Stations"),
            ("tracks", "2. Tracks"),
            ("routes", "3. Route order"),
            ("erase", "Erase"),
        )
        for index, (mode, label) in enumerate(edit_modes):
            ttk.Radiobutton(
                builder,
                text=label,
                variable=self.edit_mode_var,
                value=mode,
                command=lambda selected_mode=mode: self._set_edit_mode(selected_mode),
            ).grid(row=index // 2, column=index % 2, sticky="w", padx=2, pady=2)
        builder.columnconfigure(0, weight=1)
        builder.columnconfigure(1, weight=1)
        ttk.Label(
            builder,
            textvariable=self.current_mode_var,
            font=("TkDefaultFont", 9, "bold"),
        ).grid(row=2, column=0, columnspan=2, sticky="w", pady=(5, 0))
        ttk.Label(
            builder,
            text="Build in order: place grid-snapped stations, connect station pairs (two tracks, one each way), then click connected stations in route order.",
            wraplength=265,
            justify="left",
        ).grid(row=3, column=0, columnspan=2, sticky="w", pady=(3, 5))
        ttk.Button(builder, text="Finish route", command=self._finish_route).grid(
            row=4, column=0, sticky="ew", padx=2, pady=2
        )
        ttk.Button(builder, text="Undo route stop", command=self._undo_route_stop).grid(
            row=4, column=1, sticky="ew", padx=2, pady=2
        )
        ttk.Button(builder, text="Cancel route draft", command=self._cancel_route).grid(
            row=5, column=0, sticky="ew", padx=2, pady=2
        )
        ttk.Button(builder, text="Clear selected route", command=self._clear_selected_route).grid(
            row=5, column=1, sticky="ew", padx=2, pady=2
        )
        ttk.Button(builder, text="Add sample network", command=self._add_sample_network).grid(
            row=6, column=0, columnspan=2, sticky="ew", padx=2, pady=2
        )

        service = ttk.LabelFrame(controls, text="Dispatch trains", padding=8)
        service.pack(fill="x", pady=(0, 8))
        ttk.Label(service, text="Route").grid(row=0, column=0, sticky="w", pady=2)
        self.route_choice = ttk.Combobox(
            service, textvariable=self.route_var, state="readonly", width=17
        )
        self.route_choice.grid(row=0, column=1, sticky="ew", pady=2)
        ttk.Label(service, text="Direction").grid(row=1, column=0, sticky="w", pady=2)
        ttk.Combobox(
            service,
            textvariable=self.direction_var,
            values=("forward", "reverse"),
            state="readonly",
            width=17,
        ).grid(row=1, column=1, sticky="ew", pady=2)
        self._add_entry(service, "Max speed (m/s)", self.speed_var, 2)
        self._add_entry(service, "Acceleration (m/s²)", self.acceleration_var, 3)
        self._add_entry(service, "Braking (m/s²)", self.braking_var, 4)
        self._add_entry(service, "Station dwell (s)", self.dwell_var, 5)
        ttk.Button(service, text="Dispatch train", command=self._dispatch_train).grid(
            row=6, column=0, columnspan=2, sticky="ew", pady=(5, 0)
        )
        self._add_entry(service, "Dispatch interval (s)", self.dispatch_interval_var, 7)
        ttk.Button(
            service, text="Start frequency queue", command=self._start_dispatch_queue
        ).grid(row=8, column=0, columnspan=2, sticky="ew", pady=(3, 0))
        ttk.Button(
            service, text="Stop all queues", command=self._stop_dispatch_queues
        ).grid(row=9, column=0, columnspan=2, sticky="ew", pady=(2, 0))
        service.columnconfigure(1, weight=1)

        playback = ttk.LabelFrame(controls, text="Simulation", padding=8)
        playback.pack(fill="x", pady=(0, 8))
        self.run_button = ttk.Button(playback, text="Run", command=self._toggle_running)
        self.run_button.grid(row=0, column=0, sticky="ew", padx=2, pady=2)
        ttk.Button(playback, text="Step", command=self._step_once).grid(
            row=0, column=1, sticky="ew", padx=2, pady=2
        )
        ttk.Button(playback, text="Reset trains", command=self._reset).grid(
            row=1, column=0, sticky="ew", padx=2, pady=2
        )
        ttk.Button(playback, text="Clear trains", command=self._clear_trains).grid(
            row=1, column=1, sticky="ew", padx=2, pady=2
        )
        self._add_entry(playback, "Clock rate (×)", self.clock_rate_var, 2)
        self._add_entry(playback, "Step size (s)", self.step_seconds_var, 3)
        playback.columnconfigure(0, weight=1)
        playback.columnconfigure(1, weight=1)

        ttk.Label(
            controls,
            text="Schematic scale: 10 canvas pixels = 100 metres; stations snap to a 400-metre grid. Train speed is in m/s; acceleration and braking are in m/s².",
            wraplength=280,
            justify="left",
        ).pack(anchor="w", pady=(0, 8))
        ttk.Label(controls, textvariable=self.status_var, wraplength=280).pack(
            anchor="w", fill="x"
        )

        view = ttk.Frame(workspace)
        view.pack(side="left", fill="both", expand=True, padx=(12, 0))

        timetable_controls = ttk.LabelFrame(
            view, text="Timetable evaluation", padding=6
        )
        timetable_controls.pack(fill="x", pady=(0, 8))
        ttk.Label(timetable_controls, text="Run policy").grid(
            row=0, column=0, sticky="w", padx=2, pady=2
        )
        ttk.Combobox(
            timetable_controls,
            textvariable=self.block_policy_var,
            values=(BlockPolicy.PERMISSIVE.value, BlockPolicy.PROTECTED.value),
            state="readonly",
            width=12,
        ).grid(row=0, column=1, sticky="ew", padx=2, pady=2)
        ttk.Button(
            timetable_controls,
            text="Load timetable JSON",
            command=self._load_timetable,
        ).grid(row=0, column=2, sticky="ew", padx=2, pady=2)
        ttk.Button(
            timetable_controls,
            text="Run timetable",
            command=self._start_timetable_run,
        ).grid(row=0, column=3, sticky="ew", padx=2, pady=2)
        ttk.Label(timetable_controls, text="Station capacity").grid(
            row=1, column=0, sticky="w", padx=2, pady=2
        )
        ttk.Entry(timetable_controls, textvariable=self.station_capacity_var, width=5).grid(
            row=1, column=1, sticky="ew", padx=2, pady=2
        )
        ttk.Label(timetable_controls, text="Min dwell (s)").grid(
            row=1, column=2, sticky="w", padx=2, pady=2
        )
        ttk.Entry(
            timetable_controls, textvariable=self.station_dwell_minimum_var, width=7
        ).grid(row=1, column=3, sticky="ew", padx=2, pady=2)
        ttk.Label(timetable_controls, text="Block clearance (s)").grid(
            row=1, column=4, sticky="w", padx=2, pady=2
        )
        ttk.Entry(
            timetable_controls, textvariable=self.block_clearance_var, width=7
        ).grid(row=1, column=5, sticky="ew", padx=2, pady=2)
        ttk.Label(
            timetable_controls, textvariable=self.timetable_label_var, anchor="w"
        ).grid(row=2, column=0, columnspan=6, sticky="ew", padx=2, pady=(3, 0))
        for column in (1, 3, 5):
            timetable_controls.columnconfigure(column, weight=1)

        self.canvas = tk.Canvas(
            view,
            background="#fbfbf8",
            highlightthickness=1,
            highlightbackground="#b8b8b8",
        )
        self.canvas.pack(side="top", fill="both", expand=True)
        self.canvas.bind("<Button-1>", self._canvas_clicked)
        self.canvas.bind("<Configure>", lambda _event: self._render())

        report_panel = ttk.LabelFrame(view, text="Schedule and resource report", padding=4)
        report_panel.pack(side="bottom", fill="x", pady=(8, 0))
        report_scrollbar = ttk.Scrollbar(report_panel, orient="vertical")
        report_scrollbar.pack(side="right", fill="y")
        self.report_text = tk.Text(
            report_panel,
            height=6,
            wrap="word",
            state="disabled",
            yscrollcommand=report_scrollbar.set,
        )
        self.report_text.pack(side="left", fill="both", expand=True)
        report_scrollbar.configure(command=self.report_text.yview)
        self._refresh_timetable_report()

    @staticmethod
    def _add_entry(parent, label: str, variable, row: int) -> None:
        ttk.Label(parent, text=label).grid(row=row, column=0, sticky="w", pady=2)
        ttk.Entry(parent, textvariable=variable, width=10).grid(
            row=row, column=1, sticky="ew", pady=2
        )

    def _set_status(self, message: str) -> None:
        self.status_var.set(
            f"t = {self.simulation.time:.1f} s | {len(self.simulation.trains)} active | "
            f"{len(self.simulation.dispatch_queues)} queue(s) | "
            f"{self.simulation.completed_trains} completed — {message}"
        )

    def _set_edit_mode(self, mode: str) -> None:
        if mode not in self.EDIT_MODE_LABELS:
            self._set_status(f"unknown edit mode: {mode}")
            return
        if mode == self.active_edit_mode:
            return

        had_pending_work = bool(
            self.pending_track_station
            or self.pending_route_stations
            or self.building_route_name
        )
        self.pending_track_station = None
        self.pending_route_stations.clear()
        self.building_route_name = None
        self.active_edit_mode = mode
        self.edit_mode_var.set(mode)
        self.current_mode_var.set(f"Current step: {self.EDIT_MODE_LABELS[mode]}")
        if self.running:
            self.running = False
            self.run_button.configure(text="Run")
        message = f"Switched to {self.EDIT_MODE_LABELS[mode]} mode."
        if had_pending_work:
            message += " Unfinished selections and route draft were cleared."
        self._set_status(message)
        self._render()

    def _canvas_clicked(self, event) -> None:
        if self.active_edit_mode == "stations":
            self._place_station(event)
        elif self.active_edit_mode == "tracks":
            self._connect_track(event)
        elif self.active_edit_mode == "routes":
            self._add_route_station(event)
        else:
            self._erase_at(event.x, event.y)

    def _next_name(self, prefix: str, existing: set[str]) -> str:
        number = 1
        while f"{prefix} {number}" in existing:
            number += 1
        return f"{prefix} {number}"

    def _place_station(self, event) -> None:
        x, y = snap_canvas_position(event.x, event.y)
        if any((station.x, station.y) == (x, y) for station in self.simulation.stations.values()):
            self._set_status("A station already occupies that grid point.")
            return
        name = self._next_name("Station", set(self.simulation.stations))
        self.simulation.add_station(name, x, y)
        self._set_status(f"added {name} at grid point ({x:g}, {y:g}) m")
        self._render()

    def _station_at(self, x: float, y: float) -> str | None:
        nearby = [
            (
                math.hypot(
                    station.x * self.PIXELS_PER_METRE - x,
                    station.y * self.PIXELS_PER_METRE - y,
                ),
                name,
            )
            for name, station in self.simulation.stations.items()
        ]
        if not nearby:
            return None
        distance, name = min(nearby)
        return name if distance <= self.TRACK_HIT_TOLERANCE else None

    def _connect_track(self, event) -> None:
        station_name = self._station_at(event.x, event.y)
        if station_name is None:
            self._set_status("Click an existing station to select a track endpoint.")
            return
        if self.pending_track_station is None:
            self.pending_track_station = station_name
            self._set_status(f"selected {station_name}; click the station at the other end")
            self._render()
            return
        if station_name == self.pending_track_station:
            self._set_status("Choose a different station for the other track endpoint.")
            return
        first_station = self.pending_track_station
        try:
            self.simulation.add_track(first_station, station_name)
        except ValueError as error:
            self._set_status(str(error))
            return
        self.pending_track_station = None
        self._set_status(
            f"connected {first_station} and {station_name} with two opposite-direction tracks"
        )
        self._render()

    def _add_route_station(self, event) -> None:
        station_name = self._station_at(event.x, event.y)
        if station_name is None:
            self._set_status("Click an existing station to add it to the route order.")
            return
        if station_name in self.pending_route_stations:
            self._set_status("A station may appear only once in a route order.")
            return
        if self.pending_route_stations:
            previous = self.pending_route_stations[-1]
            if not self.simulation.has_track(previous, station_name):
                self._set_status(f"No track connects {previous} to {station_name}; add one first.")
                return
        else:
            self.building_route_name = self._next_name("Route", set(self.simulation.routes))
        self.pending_route_stations.append(station_name)
        self._set_status(
            f"route order: {' → '.join(self.pending_route_stations)}; first and last are terminals"
        )
        self._render()

    def _finish_route(self) -> None:
        if self.active_edit_mode != "routes" or self.building_route_name is None:
            self._set_status("Switch to Route order mode and click stations first.")
            return
        if len(self.pending_route_stations) < 2:
            self._set_status("A route needs at least two connected stations.")
            return
        route_name = self.building_route_name
        try:
            self.simulation.add_route(route_name, tuple(self.pending_route_stations))
        except ValueError as error:
            self._set_status(str(error))
            return
        self.building_route_name = None
        self.pending_route_stations.clear()
        self._refresh_routes(select=route_name)
        self._set_status(f"saved {route_name}; its first and last stations are terminals")
        self._render()

    def _undo_route_stop(self) -> None:
        if not self.pending_route_stations:
            self._set_status("there is no unfinished route stop to undo")
            return
        self.pending_route_stations.pop()
        if not self.pending_route_stations:
            self.building_route_name = None
        self._set_status(f"route order: {' → '.join(self.pending_route_stations)}")
        self._render()

    def _cancel_route(self) -> None:
        if self.building_route_name is None and not self.pending_route_stations:
            self._set_status("there is no route draft to cancel")
            return
        self.building_route_name = None
        self.pending_route_stations.clear()
        self._set_status("cancelled the unfinished route draft")
        self._render()

    def _clear_selected_route(self) -> None:
        route_name = self.route_var.get()
        if route_name not in self.simulation.routes:
            self._set_status("select a saved route to clear")
            return
        self.simulation.remove_route(route_name)
        self._refresh_routes()
        self._set_status(f"cleared {route_name}; its stations and tracks remain")
        self._render()

    def _add_sample_network(self) -> None:
        if self.building_route_name is not None or self.pending_track_station is not None:
            self._set_status("Finish or cancel the current edit before adding the sample network")
            return

        try:
            route_names = add_branching_sample_network(self.simulation)
        except ValueError as error:
            self._set_status(str(error))
            return
        self._refresh_routes(select=route_names[0])
        self._set_status(
            "added two approaches, a shared trunk, and two exits; select a route and dispatch"
        )
        self._render()

    def _refresh_routes(self, select: str | None = None) -> None:
        names = tuple(self.simulation.routes)
        self.route_choice.configure(values=names)
        if select in names:
            self.route_var.set(select)
        elif self.route_var.get() not in names and names:
            self.route_var.set(names[0])
        elif not names:
            self.route_var.set("")

    @staticmethod
    def _distance_to_segment(px, py, x1, y1, x2, y2) -> float:
        dx = x2 - x1
        dy = y2 - y1
        length_squared = dx * dx + dy * dy
        if length_squared == 0:
            return math.hypot(px - x1, py - y1)
        projection = max(0.0, min(1.0, ((px - x1) * dx + (py - y1) * dy) / length_squared))
        return math.hypot(px - (x1 + projection * dx), py - (y1 + projection * dy))

    def _track_at(self, x: float, y: float) -> tuple[str, str] | None:
        nearby = []
        for key in self.simulation.tracks:
            first = self.simulation.stations[key[0]]
            second = self.simulation.stations[key[1]]
            distance = self._distance_to_segment(
                x,
                y,
                first.x * self.PIXELS_PER_METRE,
                first.y * self.PIXELS_PER_METRE,
                second.x * self.PIXELS_PER_METRE,
                second.y * self.PIXELS_PER_METRE,
            )
            nearby.append((distance, key))
        if not nearby:
            return None
        distance, key = min(nearby)
        return key if distance <= self.TRACK_HIT_TOLERANCE else None

    def _erase_at(self, x: float, y: float) -> None:
        station_name = self._station_at(x, y)
        if station_name is not None:
            incident_tracks = [key for key in self.simulation.tracks if station_name in key]
            affected_routes = [
                name
                for name, route in self.simulation.routes.items()
                if station_name in route.station_names
            ]
            self.simulation.remove_station(station_name)
            self._refresh_routes()
            self._set_status(
                f"erased {station_name}, {len(incident_tracks)} track pair(s), "
                f"and {len(affected_routes)} dependent route(s)"
            )
            self._render()
            return

        track_key = self._track_at(x, y)
        if track_key is None:
            self._set_status("Click a station or track pair to erase it.")
            return
        affected_routes = [
            name
            for name, route in self.simulation.routes.items()
            if any(
                tuple(sorted((first, second))) == track_key
                for first, second in zip(route.station_names, route.station_names[1:])
            )
        ]
        self.simulation.remove_track(*track_key)
        self._refresh_routes()
        self._set_status(
            f"erased track pair {track_key[0]}–{track_key[1]} and "
            f"{len(affected_routes)} dependent route(s)"
        )
        self._render()

    def _dispatch_train(self) -> None:
        try:
            self.simulation.dispatch_train(
                self.route_var.get(),
                speed=float(self.speed_var.get()),
                dwell_time=float(self.dwell_var.get()),
                direction=self.direction_var.get(),
                acceleration=float(self.acceleration_var.get()),
                braking=float(self.braking_var.get()),
            )
        except (ValueError, TypeError) as error:
            self._set_status(str(error) if str(error) else "Choose a route and valid service values")
            return
        terminal = "first" if self.direction_var.get() == "forward" else "last"
        self._set_status(f"dispatched a train from the route's {terminal} terminal")
        self._render()

    def _start_dispatch_queue(self) -> None:
        try:
            queue = self.simulation.start_dispatch_queue(
                self.route_var.get(),
                interval=float(self.dispatch_interval_var.get()),
                speed=float(self.speed_var.get()),
                dwell_time=float(self.dwell_var.get()),
                direction=self.direction_var.get(),
                acceleration=float(self.acceleration_var.get()),
                braking=float(self.braking_var.get()),
            )
        except (ValueError, TypeError) as error:
            self._set_status(str(error) if str(error) else "Enter valid dispatch settings")
            return
        self.active_queue_names.add(queue.name)
        terminal = "first" if queue.direction == "forward" else "last"
        self._set_status(
            f"started {queue.name}: every {queue.interval:g} s from the route's {terminal} terminal"
        )
        self._render()

    def _stop_dispatch_queues(self) -> None:
        for queue_name in tuple(self.simulation.dispatch_queues):
            self.simulation.stop_dispatch_queue(queue_name)
        self.active_queue_names.clear()
        self._set_status("stopped future dispatches; trains already on the route continue")
        self._render()

    def _load_timetable(self, path: str | Path | None = None) -> None:
        if path is None:
            path = filedialog.askopenfilename(
                title="Load timetable JSON",
                filetypes=(("JSON files", "*.json"), ("All files", "*")),
            )
        if not path:
            return
        try:
            timetable = Timetable.from_json_file(path)
        except (OSError, ValueError, TypeError) as error:
            self._set_status(f"could not load timetable: {error}")
            return
        self.loaded_timetable = timetable
        self.timetable_path = Path(path)
        self.timetable_label_var.set(
            f"{self.timetable_path.name}: {len(timetable.trips)} trip(s) loaded"
        )
        self.timetable_report = None
        self._refresh_timetable_report()
        self._set_status(f"loaded timetable from {self.timetable_path.name}")

    def _start_timetable_run(self) -> None:
        if self.loaded_timetable is None:
            self._set_status("load a JSON timetable before starting a timetable run")
            return
        try:
            _prepare_timetable_run(
                self.simulation,
                self.loaded_timetable,
                self.block_policy_var.get(),
                station_capacity=int(self.station_capacity_var.get()),
                station_dwell_seconds=float(self.station_dwell_minimum_var.get()),
                block_clearance_seconds=float(self.block_clearance_var.get()),
            )
        except (ValueError, TypeError) as error:
            self._set_status(f"could not start timetable run: {error}")
            return
        self.active_queue_names.clear()
        self.block_policy_var.set(self.simulation.block_policy.value)
        self.active_timetable = self.loaded_timetable
        self.timetable_run_active = True
        self.timetable_report = None
        self._refresh_timetable_report()
        self._set_status(
            f"started {self.simulation.block_policy.value} run with "
            f"{len(self.loaded_timetable.trips)} scheduled trip(s)"
        )
        self._render()
        self._toggle_running()

    def _timetable_run_complete(self) -> bool:
        if self.active_timetable is None:
            return False
        scheduled_trip_ids = {trip.trip_id for trip in self.active_timetable.trips}
        return bool(scheduled_trip_ids) and (
            scheduled_trip_ids.issubset(self.simulation._dispatched_scheduled_trip_ids)
            and not self.simulation.trains
        )

    def _refresh_timetable_report(self) -> None:
        if self.active_timetable is not None:
            self.timetable_report = _evaluate_timetable_run(
                self.simulation, self.active_timetable
            )
            text = _format_timetable_report(
                self.timetable_report,
                self.simulation.block_policy,
                self.simulation.time,
                self._timetable_run_complete(),
            )
        elif self.loaded_timetable is None:
            text = "Load a JSON timetable to compare planned and simulated stop times."
            self.timetable_report = None
        else:
            text = (
                f"{len(self.loaded_timetable.trips)} trip(s) loaded. Build or load the "
                "matching routes, choose a policy, then run the timetable."
            )
            self.timetable_report = None

        self.report_text.configure(state="normal")
        self.report_text.delete("1.0", tk.END)
        self.report_text.insert("1.0", text)
        self.report_text.configure(state="disabled")

    def _finish_timetable_run_if_complete(self) -> bool:
        if not self.timetable_run_active or not self._timetable_run_complete():
            return False
        self.timetable_run_active = False
        self.running = False
        self.run_button.configure(text="Run")
        self._refresh_timetable_report()
        self._set_status("timetable run complete")
        return True

    def _toggle_running(self) -> None:
        if not self.running:
            try:
                rate = float(self.clock_rate_var.get())
                if not math.isfinite(rate) or rate <= 0:
                    raise ValueError("clock rate must be greater than zero")
            except ValueError as error:
                self._set_status(str(error) if str(error) else "Enter a valid clock rate")
                return
            self.running = True
            self.last_wall_time = time.monotonic()
        else:
            self.running = False
        self.run_button.configure(text="Pause" if self.running else "Run")
        self._set_status("running" if self.running else "paused")

    def _step_once(self) -> None:
        self.running = False
        self.run_button.configure(text="Run")
        try:
            seconds = float(self.step_seconds_var.get())
            self.simulation.step(seconds)
        except (ValueError, TypeError) as error:
            self._set_status(str(error) if str(error) else "Enter a valid positive step size")
            return
        if not self._finish_timetable_run_if_complete():
            self._refresh_timetable_report()
            self._set_status(f"advanced {seconds:g} simulated seconds")
        self._render()

    def _reset(self) -> None:
        self.running = False
        self.run_button.configure(text="Run")
        self.simulation.reset()
        self.active_queue_names = set(self.simulation.dispatch_queues)
        self.timetable_run_active = self.active_timetable is not None
        if not self._finish_timetable_run_if_complete():
            self._refresh_timetable_report()
        self._set_status("reset trains and restarted active queues from their first departures")
        self._render()

    def _clear_trains(self) -> None:
        self.running = False
        self.run_button.configure(text="Run")
        self.simulation.clear_trains()
        self.active_queue_names.clear()
        self.active_timetable = None
        self.timetable_run_active = False
        self._refresh_timetable_report()
        self._set_status("cleared train services; routes remain on the map")
        self._render()

    def _tick(self) -> None:
        now = time.monotonic()
        elapsed = min(max(now - self.last_wall_time, 0.0), 0.25)
        self.last_wall_time = now
        if self.running and elapsed > 0.0:
            try:
                rate = float(self.clock_rate_var.get())
                if not math.isfinite(rate) or rate <= 0:
                    raise ValueError("clock rate must be greater than zero")
                self.simulation.step(elapsed * rate)
            except (ValueError, TypeError) as error:
                self.running = False
                self.run_button.configure(text="Run")
                self._set_status(f"stopped: {error}")
            else:
                if not self._finish_timetable_run_if_complete():
                    self._refresh_timetable_report()
                    self._set_status("running")
                self._render()
        self.root.after(30, self._tick)

    def _render(self) -> None:
        if not hasattr(self, "canvas") or not self.canvas.winfo_exists():
            return
        self.canvas.delete("all")
        width = max(self.canvas.winfo_width(), 2)
        height = max(self.canvas.winfo_height(), 2)
        for x in range(0, width, GRID_SPACING_PIXELS):
            major = x % (GRID_SPACING_PIXELS * 5) == 0
            self.canvas.create_line(
                x,
                0,
                x,
                height,
                fill="#d5d9d3" if major else "#e9ebe7",
                width=1,
            )
        for y in range(0, height, GRID_SPACING_PIXELS):
            major = y % (GRID_SPACING_PIXELS * 5) == 0
            self.canvas.create_line(
                0,
                y,
                width,
                y,
                fill="#d5d9d3" if major else "#e9ebe7",
                width=1,
            )

        instructions = {
            "stations": "Click an empty grid point to add a station.",
            "tracks": "Click two station markers to connect a pair of opposite tracks.",
            "routes": "Click connected stations in travel order, then Finish route.",
            "erase": "Click a station or track pair to erase it and dependent routes.",
        }
        self.canvas.create_text(
            12,
            12,
            text=(
                f"CURRENT STEP: {self.EDIT_MODE_LABELS[self.active_edit_mode]}  |  "
                f"{instructions[self.active_edit_mode]}"
            ),
            anchor="nw",
            fill="#303b35",
            font=("TkDefaultFont", 10, "bold"),
        )
        colors = {
            route_name: self.ROUTE_COLORS[index % len(self.ROUTE_COLORS)]
            for index, route_name in enumerate(self.simulation.routes)
        }
        route_track_colors: dict[tuple[str, str], str] = {}
        terminal_stations = set()
        for route_name, route in self.simulation.routes.items():
            terminal_stations.add(route.station_names[0])
            terminal_stations.add(route.station_names[-1])
            for first, second in zip(route.station_names, route.station_names[1:]):
                route_track_colors.setdefault(
                    tuple(sorted((first, second))), colors[route_name]
                )

        for key, track in self.simulation.tracks.items():
            track_color = route_track_colors.get(key, "#777d78")
            for start_name, end_name in track.directions:
                start = self.simulation.stations[start_name]
                end = self.simulation.stations[end_name]
                dx = end.x - start.x
                dy = end.y - start.y
                length = math.hypot(dx, dy) or 1.0
                offset_x = (-dy / length) * TRACK_OFFSET_PIXELS
                offset_y = (dx / length) * TRACK_OFFSET_PIXELS
                self.canvas.create_line(
                    start.x * self.PIXELS_PER_METRE + offset_x,
                    start.y * self.PIXELS_PER_METRE + offset_y,
                    end.x * self.PIXELS_PER_METRE + offset_x,
                    end.y * self.PIXELS_PER_METRE + offset_y,
                    fill=track_color,
                    width=3,
                    arrow=tk.LAST,
                    arrowshape=(10, 12, 4),
                )

        for route_name, route in self.simulation.routes.items():
            stations = [self.simulation.stations[name] for name in route.station_names]
            coordinates = [
                coordinate
                for station in stations
                for coordinate in (
                    station.x * self.PIXELS_PER_METRE,
                    station.y * self.PIXELS_PER_METRE,
                )
            ]
            self.canvas.create_line(
                *coordinates,
                fill=colors[route_name],
                width=2,
                dash=(5, 4),
                arrow=tk.LAST,
                arrowshape=(10, 12, 4),
            )
            self.canvas.create_text(
                stations[0].x * self.PIXELS_PER_METRE + 10,
                stations[0].y * self.PIXELS_PER_METRE + 16,
                text=route_name,
                anchor="nw",
                fill=colors[route_name],
                font=("TkDefaultFont", 9, "bold"),
            )

        for name, station in self.simulation.stations.items():
            x = station.x * self.PIXELS_PER_METRE
            y = station.y * self.PIXELS_PER_METRE
            terminal = name in terminal_stations
            radius = 8 if terminal else 6
            self.canvas.create_oval(
                x - radius,
                y - radius,
                x + radius,
                y + radius,
                fill="white",
                outline="#263c33" if terminal else "#4e6258",
                width=3 if terminal else 2,
            )
            self.canvas.create_text(
                x + 10,
                y - 11,
                text=f"{name}{' (terminal)' if terminal else ''}",
                anchor="sw",
                fill="#252525",
            )

        if self.pending_track_station in self.simulation.stations:
            station = self.simulation.stations[self.pending_track_station]
            x = station.x * self.PIXELS_PER_METRE
            y = station.y * self.PIXELS_PER_METRE
            self.canvas.create_oval(
                x - 13,
                y - 13,
                x + 13,
                y + 13,
                outline="#d08a00",
                width=3,
            )

        if self.pending_route_stations:
            route_points = [
                self.simulation.stations[name]
                for name in self.pending_route_stations
                if name in self.simulation.stations
            ]
            coordinates = [
                coordinate
                for station in route_points
                for coordinate in (
                    station.x * self.PIXELS_PER_METRE,
                    station.y * self.PIXELS_PER_METRE,
                )
            ]
            if len(coordinates) >= 4:
                self.canvas.create_line(
                    *coordinates,
                    fill="#d4a017",
                    width=3,
                    dash=(6, 4),
                )
            for index, station in enumerate(route_points, start=1):
                x = station.x * self.PIXELS_PER_METRE
                y = station.y * self.PIXELS_PER_METRE
                self.canvas.create_oval(
                    x - 11,
                    y - 11,
                    x + 11,
                    y + 11,
                    outline="#d08a00",
                    width=2,
                )
                self.canvas.create_text(
                    x + 10,
                    y + 11,
                    text=str(index),
                    fill="#785900",
                    font=("TkDefaultFont", 9, "bold"),
                )

        for train in self.simulation.trains.values():
            x, y, heading_x, heading_y = _train_canvas_pose(
                self.simulation, train, self.PIXELS_PER_METRE
            )
            normal_x = -heading_y
            normal_y = heading_x
            color = colors.get(train.route_name, "#333333")
            self.canvas.create_polygon(
                x + heading_x * 8,
                y + heading_y * 8,
                x + heading_x * 1.5 + normal_x * 2.5,
                y + heading_y * 1.5 + normal_y * 2.5,
                x - heading_x * 7 + normal_x * 2.5,
                y - heading_y * 7 + normal_y * 2.5,
                x - heading_x * 7 - normal_x * 2.5,
                y - heading_y * 7 - normal_y * 2.5,
                x + heading_x * 1.5 - normal_x * 2.5,
                y + heading_y * 1.5 - normal_y * 2.5,
                fill=color,
                outline="#202020",
                width=1,
            )
            self.canvas.create_text(
                x,
                y - 13,
                text=f"{train.name} {train.current_speed:.1f} m/s",
                anchor="s",
                fill="#202020",
                font=("TkDefaultFont", 8, "bold"),
            )

        if not self.simulation.stations:
            self.canvas.create_text(
                max(width / 2, 2),
                max(height / 2, 2),
                text="Choose Add stations and click grid intersections to begin",
                fill="#777777",
                font=("TkDefaultFont", 14),
            )

    def _close(self) -> None:
        self.running = False
        self.root.destroy()


def main() -> None:
    """Launch the track builder and simulator window."""
    if tk is None:
        raise SystemExit(
            "Tkinter is not available. Install a Python build that includes Tcl/Tk."
        ) from _tkinter_import_error
    root = tk.Tk()
    TrackSimulatorVisualizer(root)
    root.mainloop()


if __name__ == "__main__":
    main()