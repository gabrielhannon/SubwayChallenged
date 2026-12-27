---
sessionId: session-261127-145508-wdb9
---

# Requirements

### Overview & Goals
Replace the timetable-harmonics prototype as the project's active simulation direction with a small, editable 2D station-and-track builder and train simulator. The model uses metre coordinates, linear acceleration and braking, station dwell, terminal dispatch in either route direction, and optional frequency-based dispatch queues.

### Scope
- Deprecate the spring-and-damper visualizer and its documentation as the active approach, while retaining them as clearly labeled historical reference.
- Add a standard-library simulation model and a basic Tkinter 2D editor/viewer for routes, stations, and trains.
- Build the network in order: grid-snapped stations, explicit paired bidirectional track connections, then ordered routes using connected stations; allow erasing stations/tracks and clearing routes without stale references.
- Use a 400-metre station placement grid and a schematic canvas scale of 0.1 pixels per metre; let trains accelerate, cruise up to a speed limit, and brake to a stop at stations.
- Support manual dispatch from either terminal and repeating dispatch queues at a configured simulation-time interval; keep queue control and train movement in the model rather than the UI.
- Orient train markers along their current route segment; do not infer direction from geometry alone.
- Do not add GTFS integration, collision handling, passenger behavior, timetable evaluation, or third-party application dependencies in this milestone.

# Technical Design

### Current Implementation
The repository already has a `src/subway_analytics/timetable_harmonics/` spring-and-damper model and Tkinter visualizer, plus `docs/timetable-harmonics.md` and unit tests. That model does not represent station routes or terminal service. The existing project otherwise remains a lightweight Python scaffold with no GUI dependencies declared.

### Key Decisions
- Build the simulation as plain Python dataclasses and methods, independent from Tkinter, so route movement can be unit-tested and edited directly.
- Represent each route as an ordered list of stations with 2D metre coordinates. Trains follow straight segments using configured maximum speed, constant linear acceleration and braking, and a full stop/dwell at each nonterminal station before leaving the active simulation at the opposite terminal.
- Use analytic constant-acceleration phases with stopping-distance-based braking so movement is independent of visualizer frame rate; treat each 400-metre editor grid interval as 40 canvas pixels (0.1 pixels per metre).
- Represent frequency service as a simulation-time dispatch queue: start with an immediate train, then send another at each configured interval; stopping a queue does not remove trains already in motion.
- Store each train's direction relative to the saved route order. A reverse dispatch traverses the same route in reverse, and the visualizer derives train heading from the current segment vector.
- Represent each station-to-station connection as a paired, bidirectional track; validate that every adjacent station pair in an ordered route has a track connection.
- Use Tkinter only as a thin local editor/viewer with explicit station, track, route, and erase modes. Snap station placement to a visible grid, clear transient selections/drafts on mode changes, and remove dependent tracks/routes/services when their source objects are erased.
- Keep the old harmonics code but label its package and documentation deprecated; do not use it as a dependency for the new simulator.
- Use only standard-library dependencies; keep GTFS, collision handling, passengers, and scheduled timetable evaluation out of scope.

```mermaid
graph LR
  B[2D route builder] --> S[Station and route model]
  S --> T[Train movement and dwell]
  T --> V[2D Tkinter view]
```

### File Structure
- `src/subway_analytics/track_simulator/` — new independent route, station, train, and simulation model plus Tkinter visualizer.
- `tests/` — deterministic tests for route building, accelerated/braked movement, station dwell, frequency dispatch timing, and terminal removal.
- `docs/timetable-harmonics.md` and the old package — retain with a clear deprecated notice, pointing to the replacement.
- `README.md` — describe how to run and use the new simulator and identify the old harmonics prototype as deprecated.
- Existing GTFS/config/data scaffolding and `.gitignore` remain unchanged.

# Testing

### Validation Approach
- Unit-test station and route validation, paired-track connectivity, deletion cascades, acceleration/braking, speed limits, intermediate station dwell, queue interval/cancel/reset behavior, and terminal removal.
- Keep grid snapping and editor-mode transition tests independent from display availability; smoke-check Tkinter editing when a display is available.
- Run the existing test suite and compile the new Python modules.

### Constraints
- No separate server/backend or external GUI/physics framework.
- No collision/headway protection, passenger boarding/alighting, scheduled timetable evaluation, or GTFS integration in this MVP.

# Delivery Steps

### ✓ Step 1: Inspect and deprecate the harmonics prototype
The former spring-and-damper interface is clearly marked as a retired experiment rather than the active train simulation.
- Inspect package exports, README entries, documentation, and tests referencing `timetable_harmonics`.
- Add deprecation notices that point users to the new route simulator; do not delete the historical model.

### ✓ Step 2: Implement route and train simulation model
The initial display-independent model introduced 2D ordered routes and predictable train movement; Step 7 records the later acceleration and dispatch-queue extension.
- Add station, route, and train state with validation for route construction and service parameters.
- Advance trains through route segments, dwell at intermediate stations, and remove them at the destination terminal.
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

### ✓ Step 5: Add staged station, track, and route editing
The editor enforces build order and leaves no stale references when the network is edited.
- Snap new stations to a visible canvas grid; add stations before tracks, then create ordered routes only through existing track connections.
- Model and render two opposite-direction tracks for every station connection; expose explicit station, track, route, and erase editing modes.
- Support erasing stations and tracks and clearing routes; cascade removal of dependent routes/train services and clear in-progress selections when changing modes.
- Add deterministic model and editor-state tests for topology validation, deletion cascades, grid snapping, and mode transitions; update the simulator workflow documentation and run the test suite.

### ✓ Step 6: Add direction-aware trains and dispatch from either terminal
Trains can travel either way over a saved route, and their displayed heading follows the current segment.
- Add a route-direction choice to dispatch controls and retain that direction in train/service state so reset restores the selected terminal.
- Traverse station order forward or reverse, including intermediate dwell and correct removal at the opposite terminal.
- Render trains with a visible directional marker aligned to the current segment vector, and document the direction control.
- Add deterministic tests for both dispatch directions, segment orientation, dwell, and terminal completion; run the suite and GUI smoke checks where available.

### ✓ Step 7: Add real-world scale, acceleration/braking, and frequency dispatch
Train motion uses metre-based station coordinates with practical acceleration and station stopping, while queues generate service at fixed simulation-time intervals.
- Set the editor grid to 400 metres per station interval and the schematic canvas to 0.1 pixels per metre.
- Add maximum speed, linear acceleration, braking, and analytic stopping-distance behavior to train state and simulation stepping.
- Add reusable dispatch queues with immediate first departure, repeated terminal dispatch, cancellation, and reset behavior; expose service settings in the visualizer.
- Document units, model equations, queue semantics, scale, and known limitations; cover movement and queue edge cases in tests.

# Future Roadmap

Keep these items as follow-up work; they are intentionally outside the current movement/dispatch milestone:
- Track interactions: block occupancy, train separation/headway protection, junction conflicts, and signal or reservation behavior.
- Refined speed profiles: track-specific speed limits, vehicle length, grade/curve effects, jerk-limited acceleration, and operational braking constraints.
- Platforms and passengers: platform-specific waiting counts, train capacity, destination-aware boarding/alighting, and passenger-driven dwell time.
- Timetable evaluation: scheduled arrival/departure times, delay and headway metrics, repeated turnbacks, and service comparison.
- Data and usability: GTFS/GTFS-Realtime integration, persistence/export, geographic or surveyed geometry, and performance profiling/caching for larger visualizations.