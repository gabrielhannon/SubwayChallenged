"""Deprecated one-dimensional train and spring simulation.

This historical model does not represent stations or route movement. Use
``subway_analytics.track_simulator`` for the current simulation direction.
"""

from dataclasses import dataclass
import math


def _require_finite(name: str, value: float) -> None:
    if not math.isfinite(value):
        raise ValueError(f"{name} must be finite")


@dataclass
class Train:
    """A point-mass vehicle moving along a one-dimensional track."""

    name: str
    position: float
    mass: float = 1.0
    velocity: float = 0.0

    def __post_init__(self) -> None:
        if not self.name:
            raise ValueError("train name must not be empty")
        _require_finite("position", self.position)
        _require_finite("mass", self.mass)
        _require_finite("velocity", self.velocity)
        if self.mass <= 0:
            raise ValueError("mass must be greater than zero")


@dataclass(frozen=True)
class Spring:
    """A spring-damper connection with an oriented pair of train endpoints."""

    train_a: str
    train_b: str
    stiffness: float
    rest_length: float
    damping: float = 0.0

    def __post_init__(self) -> None:
        if not self.train_a or not self.train_b:
            raise ValueError("spring endpoints must have train names")
        if self.train_a == self.train_b:
            raise ValueError("a spring must connect two different trains")
        for name, value in (
            ("stiffness", self.stiffness),
            ("rest_length", self.rest_length),
            ("damping", self.damping),
        ):
            _require_finite(name, value)
        if self.stiffness < 0:
            raise ValueError("stiffness must not be negative")
        if self.rest_length < 0:
            raise ValueError("rest_length must not be negative")
        if self.damping < 0:
            raise ValueError("damping must not be negative")


class Simulation:
    """Advance train positions under internal spring and damping forces.

    The simulation uses semi-implicit Euler integration at a fixed time step.
    It models an unbounded line: there are no track ends or collision rules.
    """

    def __init__(self, time_step: float = 0.01) -> None:
        _require_finite("time_step", time_step)
        if time_step <= 0:
            raise ValueError("time_step must be greater than zero")
        self.time_step = time_step
        self.time = 0.0
        self.trains: dict[str, Train] = {}
        self.springs: list[Spring] = []

    def add_train(
        self,
        name: str,
        position: float,
        mass: float = 1.0,
        velocity: float = 0.0,
    ) -> Train:
        """Add and return a train, rejecting duplicate names."""
        if name in self.trains:
            raise ValueError(f"train {name!r} already exists")
        train = Train(name=name, position=position, mass=mass, velocity=velocity)
        self.trains[name] = train
        return train

    def add_spring(
        self,
        train_a: str,
        train_b: str,
        stiffness: float,
        rest_length: float,
        damping: float = 0.0,
    ) -> Spring:
        """Connect two existing trains and return their spring-damper link."""
        if train_a not in self.trains or train_b not in self.trains:
            raise ValueError("both spring endpoints must be added trains")
        spring = Spring(train_a, train_b, stiffness, rest_length, damping)
        self.springs.append(spring)
        return spring

    def calculate_forces(self) -> dict[str, float]:
        """Return each train's net force without changing simulation state."""
        forces = {name: 0.0 for name in self.trains}
        for spring in self.springs:
            train_a = self.trains[spring.train_a]
            train_b = self.trains[spring.train_b]
            extension = train_b.position - train_a.position - spring.rest_length
            relative_velocity = train_b.velocity - train_a.velocity
            force_on_b = (
                -spring.stiffness * extension
                - spring.damping * relative_velocity
            )
            forces[spring.train_a] -= force_on_b
            forces[spring.train_b] += force_on_b
        return forces

    def step(self, steps: int = 1) -> None:
        """Advance a positive number of fixed-size time steps."""
        if isinstance(steps, bool) or not isinstance(steps, int) or steps < 1:
            raise ValueError("steps must be a positive integer")

        for _ in range(steps):
            forces = self.calculate_forces()
            for name, train in self.trains.items():
                train.velocity += forces[name] / train.mass * self.time_step
                train.position += train.velocity * self.time_step
            self.time += self.time_step

    def is_settled(self, tolerance: float = 1e-3) -> bool:
        """Whether every train's speed and net force are within tolerance."""
        _require_finite("tolerance", tolerance)
        if tolerance < 0:
            raise ValueError("tolerance must not be negative")
        forces = self.calculate_forces()
        return all(
            abs(train.velocity) <= tolerance
            and abs(forces[name]) <= tolerance
            for name, train in self.trains.items()
        )

    def run_until_settled(
        self, max_steps: int = 100_000, tolerance: float = 1e-3
    ) -> int | None:
        """Advance until settled; return steps used, or ``None`` at the limit."""
        if isinstance(max_steps, bool) or not isinstance(max_steps, int) or max_steps < 1:
            raise ValueError("max_steps must be a positive integer")
        if self.is_settled(tolerance):
            return 0
        for step_count in range(1, max_steps + 1):
            self.step()
            if self.is_settled(tolerance):
                return step_count
        return None