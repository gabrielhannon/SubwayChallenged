# Timetable harmonics simulation

> **Deprecated:** This spring-and-damper model is retained as a historical experiment and is not the active train-simulation direction. It does not model routes, stations, terminal service, or timetable movement. Use `subway_analytics.track_simulator` for the station-based simulator.

`subway_analytics.timetable_harmonics` is a small, editable physics model for exploring how spring-linked vehicles move toward relative spacing. It is intentionally separate from GTFS loading, optimization, and visualization; it uses only the Python standard library.

## Model

The track is an unbounded one-dimensional line. Each train is a point mass with position `x`, velocity `v`, and positive mass `m`. A spring connects two named trains, `a` and `b`, and has stiffness `k`, rest length `L`, and damping coefficient `c`. The spring endpoints are oriented: `train_b` is expected to be `rest_length` units ahead of `train_a`.

For each connection, define the signed extension and relative velocity as:

```text
extension = x_b - x_a - L
relative_velocity = v_b - v_a
```

The force applied to `b` is:

```text
F_b = -k * extension - c * relative_velocity
F_a = -F_b
```

Forces from all connected springs are summed per train. The equal-and-opposite pair conserves total momentum in the absence of external forces; damping removes relative motion. A train not connected by a spring has no force in this model.

## Units and numerical method

Use a consistent unit system. SI units are recommended: position and rest length in metres, mass in kilograms, time in seconds, stiffness in newtons per metre, damping in newton-seconds per metre, and velocity in metres per second.

`Simulation` uses a fixed `time_step` and semi-implicit Euler integration. At each step it calculates forces from the current state, updates velocity from acceleration (`F / m`), then updates position using the new velocity. This method is easy to inspect and generally behaves better for oscillators than explicit Euler, but a large step can still make the simulation inaccurate or unstable.

For a single spring linking masses `m_a` and `m_b`, the reduced mass is `mu = m_a * m_b / (m_a + m_b)` and its undamped angular frequency is approximately `sqrt(k / mu)`. Choose the time step much smaller than the corresponding period `2 * pi * sqrt(mu / k)`; smaller steps improve resolution at the cost of more computation. The right value depends on the stiffest spring and lightest connected trains.

## Minimal use

```python
from subway_analytics.timetable_harmonics import Simulation

simulation = Simulation(time_step=0.01)
simulation.add_train("A", position=0.0, mass=1.0)
simulation.add_train("B", position=20.0, mass=1.0)
simulation.add_spring(
    "A", "B", stiffness=1.0, rest_length=10.0, damping=2.0
)

steps_used = simulation.run_until_settled(max_steps=20_000, tolerance=1e-3)
print(steps_used, simulation.trains["A"].position, simulation.trains["B"].position)
```

`calculate_forces()` inspects current net forces without advancing time. `step()` advances one fixed time step by default, or a requested positive number of steps. `is_settled()` checks that every train's speed and net force are at or below a tolerance. `run_until_settled()` returns the number of steps taken, or `None` if the limit is reached.

## Interactive visualizer

The Tkinter visualizer is part of the Python standard library and runs the same `Simulation` model shown above. From the repository root, start it with Python 3.10 or later:

```bash
PYTHONPATH=src python3 -m subway_analytics.timetable_harmonics.visualizer
```

On Windows PowerShell, set the source path and launch the module with:

```powershell
$env:PYTHONPATH = "src"
python -m subway_analytics.timetable_harmonics.visualizer
```

Use **Load example** to create three trains connected by two spring-dampers. Add trains with their name, initial position, mass, and velocity; choose two trains and connect them with a spring by setting stiffness, rest length, and damping. Drag a train on the track to reposition it (dragging sets its velocity to zero). The simulation controls start or pause continuous stepping, advance one step, reset trains to their configured starting state, or clear the configuration. **Time step** is the simulated seconds per calculation; **Steps per frame** controls how many calculations run on each display refresh, changing playback speed without changing the model timestep.

The drawing reports train positions, velocities, and net forces, and shows each spring's parameters and force on its Train B endpoint. The line is unbounded: track-end constraints, train ordering, collision detection, and pass-through handling are not implemented. Python must include Tcl/Tk; on some Linux distributions that is provided by a separate `python3-tk` system package.

## Current limitations

- No track start/end boundaries, stations, route geometry, or external forces.
- No explicit collision detection, train ordering, or pass-through handling. Spring endpoints use signed relative position; this is a simple exploratory model, not a collision-safe vehicle simulation.
- No schedule, dwell time, acceleration limits, or GTFS/GTFS-Realtime integration.
- A settled state is determined by speed and net force tolerances; it does not mean that each spring has zero tension. A connected multi-train system can balance with nonzero individual spring forces.
- The Tkinter viewer is a thin interface over this model; keep physics changes in `simulation.py` rather than duplicating equations in the display.