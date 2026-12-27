"""Reusable branching network for track-simulator examples."""

from __future__ import annotations

from .simulation import Simulation


SAMPLE_STATIONS = (
    ("West Terminal", 400.0, 1200.0),
    ("West Junction", 800.0, 1200.0),
    ("North Terminal", 1200.0, 400.0),
    ("North Junction", 1200.0, 800.0),
    ("Merge", 1200.0, 1200.0),
    ("Trunk Mid", 1600.0, 1200.0),
    ("Split", 2000.0, 1200.0),
    ("East Junction", 2400.0, 800.0),
    ("East Terminal", 2800.0, 400.0),
    ("South Junction", 2400.0, 1600.0),
    ("South Terminal", 2800.0, 2000.0),
)

SAMPLE_TRACKS = (
    ("West Terminal", "West Junction"),
    ("West Junction", "Merge"),
    ("North Terminal", "North Junction"),
    ("North Junction", "Merge"),
    ("Merge", "Trunk Mid"),
    ("Trunk Mid", "Split"),
    ("Split", "East Junction"),
    ("East Junction", "East Terminal"),
    ("Split", "South Junction"),
    ("South Junction", "South Terminal"),
)

SAMPLE_ROUTES = (
    (
        "Sample West-East",
        (
            "West Terminal",
            "West Junction",
            "Merge",
            "Trunk Mid",
            "Split",
            "East Junction",
            "East Terminal",
        ),
    ),
    (
        "Sample West-South",
        (
            "West Terminal",
            "West Junction",
            "Merge",
            "Trunk Mid",
            "Split",
            "South Junction",
            "South Terminal",
        ),
    ),
    (
        "Sample North-East",
        (
            "North Terminal",
            "North Junction",
            "Merge",
            "Trunk Mid",
            "Split",
            "East Junction",
            "East Terminal",
        ),
    ),
    (
        "Sample North-South",
        (
            "North Terminal",
            "North Junction",
            "Merge",
            "Trunk Mid",
            "Split",
            "South Junction",
            "South Terminal",
        ),
    ),
)


def add_branching_sample_network(simulation: Simulation) -> tuple[str, ...]:
    """Add two approaches, a shared trunk, and two exits to a simulation."""
    station_names = {name for name, _, _ in SAMPLE_STATIONS}
    route_names = {name for name, _ in SAMPLE_ROUTES}
    conflicting_names = sorted(station_names.intersection(simulation.stations))
    conflicting_routes = sorted(route_names.intersection(simulation.routes))
    if conflicting_names or conflicting_routes:
        conflicts = conflicting_names + conflicting_routes
        raise ValueError(
            f"sample network names are already in use: {', '.join(conflicts)}"
        )

    occupied_coordinates = {
        (station.x, station.y) for station in simulation.stations.values()
    }
    overlapping_points = [
        name
        for name, x, y in SAMPLE_STATIONS
        if (x, y) in occupied_coordinates
    ]
    if overlapping_points:
        raise ValueError(
            "sample network grid points are already occupied: "
            + ", ".join(overlapping_points)
        )

    for name, x, y in SAMPLE_STATIONS:
        simulation.add_station(name, x, y)
    for first, second in SAMPLE_TRACKS:
        simulation.add_track(first, second)
    for route_name, station_order in SAMPLE_ROUTES:
        simulation.add_route(route_name, station_order)
    return tuple(route_name for route_name, _ in SAMPLE_ROUTES)


__all__ = [
    "SAMPLE_ROUTES",
    "SAMPLE_STATIONS",
    "SAMPLE_TRACKS",
    "add_branching_sample_network",
]