"""Deprecated one-dimensional spring-and-damper train-spacing experiment.

Use :mod:`subway_analytics.track_simulator` for station-and-route simulations.
This package remains for historical reference.
"""

from .simulation import Simulation, Spring, Train

__all__ = ["Simulation", "Spring", "Train"]