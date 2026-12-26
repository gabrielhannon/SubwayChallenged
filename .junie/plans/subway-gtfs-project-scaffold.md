---
sessionId: session-261127-145508-wdb9
---

# Requirements

### Overview & Goals
Replace the timetable-harmonics prototype as the project's active simulation direction with a small, editable 2D station-and-track builder and train simulator. Trains travel route segments at constant speed, dwell at intervening stations, and are removed after reaching the final terminal.

### Scope
- Deprecate the spring-and-damper visualizer and its documentation as the active approach, while retaining them as clearly labeled historical reference.
- Add a standard-library simulation model and a basic Tkinter 2D editor/viewer for routes, stations, and trains.
- Keep movement rules deliberately simple: constant speed between stations, configurable dwell at intermediate stations, and train removal at the destination terminal.
- Do not add GTFS integration, acceleration, collisions, timetables, or third-party application dependencies.

# Technical Design

### Current Implementation
The repository already has a `src/subway_analytics/timetable_harmonics/` spring-and-damper model and Tkinter visualizer, plus `docs/timetable-harmonics.md` and unit tests. That model does not represent station routes or terminal service. The existing project otherwise remains a lightweight Python scaffold with no GUI dependencies declared.

### Key Decisions
- Build the simulation as plain Python dataclasses and methods, independent from Tkinter, so route movement can be unit-tested and edited directly.
- Represent each route as an ordered list of stations with 2D coordinates. Trains interpolate along straight segments at a fixed configured speed, dwell only at nonterminal stations, and leave the active simulation when they reach the final station.
- Use Tkinter only as a thin local editor/viewer: click to add stations to a route, finish a route, choose a route and service parameters, dispatch trains, and run/pause/reset the clock.
- Keep the old harmonics code but label its package and documentation deprecated; do not use it as a dependency for the new simulator.
- Use only standard-library dependencies; keep GTFS and advanced operations behavior out of scope.

```mermaid
graph LR
  B[2D route builder] --> S[Station and route model]
  S --> T[Train movement and dwell]
  T --> V[2D Tkinter view]
```

### File Structure
- `src/subway_analytics/track_simulator/` — new independent route, station, train, and simulation model plus Tkinter visualizer.
- `tests/` — deterministic tests for route building, constant-speed segment movement, station dwell, and terminal removal.
- `docs/timetable-harmonics.md` and the old package — retain with a clear deprecated notice, pointing to the replacement.
- `README.md` — describe how to run and use the new simulator and identify the old harmonics prototype as deprecated.
- Existing GTFS/config/data scaffolding and `.gitignore` remain unchanged.

# Testing

### Validation Approach
- Unit-test station and route validation, fixed-speed travel, intermediate station dwell, and removal at the final terminal.
- Run the existing test suite and compile the new Python modules.
- Smoke-check the Tkinter launch path where a display is available; keep model tests independent from display availability.

### Constraints
- No separate server/backend or external GUI/physics framework.
- No acceleration, braking curves, collisions, bidirectional dispatch, schedules, or GTFS integration in this MVP.

# Delivery Steps

### ✓ Step 1: Inspect and deprecate the harmonics prototype
The former spring-and-damper interface is clearly marked as a retired experiment rather than the active train simulation.
- Inspect package exports, README entries, documentation, and tests referencing `timetable_harmonics`.
- Add deprecation notices that point users to the new route simulator; do not delete the historical model.

### ✓ Step 2: Implement route and train simulation model
The display-independent model supports 2D ordered routes and predictable train movement.
- Add station, route, and train state with validation for route construction and service parameters.
- Advance trains at constant speed between stations, dwell at intermediate stations, and remove trains at the route's final terminal.
- Cover model behavior and edge cases with unit tests.

### ✓ Step 3: Add the minimal 2D track builder and visualizer
Contributors can build a route, dispatch trains, and observe their movement in a local window.
- Create/finish a route by placing stations on a 2D canvas; support multiple separate routes.
- Add train dispatch controls for route, speed, and dwell, plus run, pause, step, and reset controls.
- Render station markers, route segments, active trains, and labels without moving simulation logic into the UI.

### ✓ Step 4: Document and verify the replacement
README instructions explain the new MVP and its deliberately limited behavior.
- Document the launch command, route-building workflow, movement assumptions, and limitations.
- Run the unit suite, syntax compilation, and a GUI smoke check if the environment supports a display.