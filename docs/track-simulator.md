# 2D track builder and train simulator

`subway_analytics.track_simulator` is a small, editable route-and-train simulation. Its Python model is kept separate from the Tkinter window so route geometry and movement rules can be read, changed, and tested without a graphical display.

## Run the visualizer

Use Python 3.10 or later with Tcl/Tk from the repository root:

```bash
PYTHONPATH=src python3 -m subway_analytics.track_simulator.visualizer
```

On Windows PowerShell:

```powershell
$env:PYTHONPATH = "src"
python -m subway_analytics.track_simulator.visualizer
```

## Build and run a route

1. Select **1. Stations**, then click empty grid intersections to add stations. The grid spacing is 40 pixels (400 metres); a station cannot share an occupied grid point.
2. Select **2. Tracks**, then click two station markers to connect them. Each connection is a pair of parallel tracks, with arrows showing travel in both directions.
3. Select **3. Route order**, click connected stations in travel order, then click **Finish route**. Route order is shown on the map; the first and last stations are the terminals. **Undo route stop** and **Cancel route draft** edit or discard the unfinished order.
4. Choose a saved route and direction, then set maximum speed (m/s), acceleration and braking (m/s²), and intermediate-station dwell (s). Click **Dispatch train** for one train, or set a **Dispatch interval (s)** and click **Start frequency queue** to send the first train immediately and repeat at that interval. **Forward** starts at the route's first terminal; **reverse** starts at the last terminal. **Stop all queues** cancels future departures but leaves dispatched trains running.
5. Click **Run** to advance in real time, or use **Step** for one configured simulation-time step. **Clock rate** changes playback speed; **Step size** sets simulated seconds per step. **Reset trains** resets simulation time, manual trains, and active queues (each active queue sends a fresh first train at time zero); **Clear trains** removes trains and queues while keeping the network.

Select **Erase** and click a station or track pair to remove it. Erasing a station also removes its incident tracks and any routes that use it; erasing a track removes routes that depend on that connection and their train services and queues. **Clear selected route** removes only the selected route and its services, preserving stations and tracks. Switching editor modes clears any unfinished endpoint selection or route draft. **Add sample network** adds a ready-made branching example, if its names and grid points are free. The canvas is a schematic at 0.1 pixels per metre (10 pixels = 100 metres); the 400-metre editor grid controls station spacing, not geographic placement. Network and service state is not saved when the window closes.

## Movement model

The model is implemented in `src/subway_analytics/track_simulator/simulation.py` using ordinary Python dataclasses and no external physics library. A `Station` has a name and finite `x`/`y` coordinates in metres. It does **not** store an inbound direction, platform, or approach identity. A `TrackPair` connects two stations with two parallel tracks, one in each direction. A `Route` is an ordered list of at least two station names, and every neighboring pair must have a track connection. Its first and last stations are terminals; the selected direction determines which one is the origin and which is the destination. Any stations between them are stops.

The simulation uses metres, seconds, metres per second, and metres per second squared. A train stores its maximum speed, positive linear acceleration, positive braking deceleration, current speed, and dwell duration. It starts from rest, accelerates at the configured rate up to the speed limit, cruises when possible, and brakes to a full stop at each station. The model calculates the switch to braking from stopping distance (`v² / (2 × braking)`), and integrates each constant-acceleration phase analytically rather than depending on display frame rate. A segment of length `d` may not be long enough to reach maximum speed; for a rest-to-rest segment with no speed-cap plateau, its peak speed is `sqrt(2 × d × acceleration × braking / (acceleration + braking))`. Intermediate stations apply the configured dwell in either direction. A train is removed from `trains` at the opposite terminal, and `completed_trains` is incremented.

`dispatch_train(...)` creates a train at the selected route terminal. It departs immediately in permissive mode; protected mode may hold it there until its reservations are available. `start_dispatch_queue(route_name, interval, speed, ...)` creates a named frequency queue and creates its first train immediately; later trains are created at `interval`-second simulation-time boundaries, even when one call to `step()` spans several departures. Protected reservations may hold any of those trains before departure. Multiple queues can run at once. Scheduled trips are created at their planned departure times as `step()` advances across those times, and protected holds can make their actual departures later than planned. `stop_dispatch_queue(name)` cancels future trains but does not stop trains already in motion. `reset()` returns manually dispatched trains to their origins and restarts each active queue with one train at time zero; `clear_trains()` also removes all queues.

## Blocks, stations, and release behavior

Each pair of adjacent route stations is one block resource. Its ID is the **ordered** pair of station names: `A → B` and `B → A` are separate resources, matching the two physical tracks in a `TrackPair`. Each directed block has capacity one. In permissive timetable runs, actual departure/arrival events are converted to block intervals and overlapping use is reported without changing train movement. The block-clearance setting extends an observed block interval beyond arrival; it is intended as a simple headway buffer, not a signal model.

Station resources are different: the resource ID is only the station name, shared across every route and approach. The configurable station capacity defaults to one. In permissive runs, occupancy is the observed interval from arrival to departure; configured minimum station dwell supplies a conservative lower bound when events have no dwell interval. This means the current model **cannot distinguish which direction a train is arriving from at a station**, nor assign separate inbound/outbound platforms. The train's route and `forward`/`reverse` state determine its movement direction, but station events contain only the trip ID, station name, event kind, and time. The approach is inferable from a known route's stop order, not represented as a station-resource dimension.

In protected mode, when a train is dispatched, the model plans and reserves the directed blocks and station resources along its route. If a block or destination station cannot be reserved for the planned interval, the affected departure is delayed at the preceding station; the hold log names the blocking resource and service, and later stop times inherit that delay. Origin station conflicts can also hold a train before its first departure. Block occupancy includes the configured clearance after modeled travel; station reservations cover the planned stop interval plus clearance, subject to the configured minimum dwell. A reservation is a half-open interval `[start, end)`: it becomes available at its end time, and the simulator discards expired reservations as simulation time advances. Permissive mode only reports conflicts; it never gates departure. Manual dispatch and the first frequency-queue train are created at the selected terminal immediately; later frequency trains are created on their interval boundaries. Scheduled trips are created at their timetable departure times. In protected mode, any of these trains can be held at the origin or a preceding stop until its reservation is available.

### Branching sample network

Click **Add sample network** to create 11 stations, 10 bidirectional track pairs, and four alternative routes. Two approaches merge into the common trunk, then the trunk splits into two exits:

```mermaid
graph LR
  W[West Terminal] --> WJ[West Junction] --> M[Merge]
  N[North Terminal] --> NJ[North Junction] --> M
  M --> T[Trunk Mid] --> S[Split]
  S --> EJ[East Junction] --> E[East Terminal]
  S --> SJ[South Junction] --> ST[South Terminal]
```

The four forward route choices are West–East, West–South, North–East, and North–South; each uses both shared trunk segments. Reverse dispatch runs the selected route back toward its other terminal. The arrows above describe the example route paths; every drawn connection still has a separate track in each physical direction. Permissive analysis will treat each shared trunk direction as one common block across those routes, and the `Merge`/`Split` station resources are shared across approaches. Junction geometry, turn conflicts, and direction-specific platforms are not modeled.

## Timetable input and evaluation

Timetables are JSON files with a top-level `trips` list. Each trip includes a stable `trip_id`, `route_name`, `direction`, `departure_time`, movement profile (`speed`, `acceleration`, `braking`, `dwell_time`), and ordered `stop_times`. Time values are seconds from simulation time zero. The first stop has a departure only, the final stop has an arrival only, and each intermediate stop has both; the first departure must match `departure_time`. Stops must list every route station in route order, reversed for a `reverse` trip, and times must be nondecreasing.

`configs/timetable.example.json` is a ready-to-load example for **Sample West-East** in the branching network created by **Add sample network**. For a different map, edit `route_name` and station names to match its saved route. For example:

```json
{
  "trips": [
    {
      "trip_id": "T1",
      "route_name": "Example Line",
      "direction": "forward",
      "departure_time": 0,
      "speed": 22,
      "acceleration": 0.8,
      "braking": 1,
      "dwell_time": 20,
      "stop_times": [
        {"station": "North Terminal", "departure_time": 0},
        {"station": "Central", "arrival_time": 60, "departure_time": 80},
        {"station": "South Terminal", "arrival_time": 140}
      ]
    }
  ]
}
```

In the visualizer, click **Add sample network**, choose **Load timetable JSON**, and select the file. Choose **permissive** or **protected**, configure station capacity, minimum station dwell, and block clearance, then click **Run timetable**. Starting this run clears active trains and frequency queues but keeps the network; it replays the loaded schedule from time zero. Manual dispatch and frequency queues remain available outside a timetable run.

- **Permissive** preserves train movement and reports overlapping actual station and directed-block occupancy. `A → B` and `B → A` are separate block resources. Station occupancy uses the observed arrival/departure interval, with the configured minimum dwell as a conservative fallback.
- **Protected** reserves route blocks and station resources so a train cannot enter an occupied resource. If the next block or destination station is unavailable, the train waits at its preceding stop; reservations include the configured block-clearance interval. Actual stop times show propagated delay, while hold entries name the blocking resource and train. Shift advisories suggest moving the affected stop's departure later by at least the hold duration; they do not modify the source timetable.
- The report lists each planned and actual stop event, delay in seconds (negative means early), conflicts, holds, and advisories. A missing actual event is shown as pending until the run reaches it.

`Timetable.from_json_file(path)` loads the same format for headless use. `Simulation.schedule_trip(trip)` or `Simulation.add_timetable(timetable)` adds scheduled departures to the model. `BlockManager.analyze(timetable, simulation.events)` can report permissive occupancy, and `TimetableEvaluator.evaluate(...)` combines those conflicts with schedule adherence and protected holds.

This is a timetable-evaluation approximation, **not real-world signaling or a safety system**. It models one directed block per adjacent station pair and a configurable shared station capacity; it has no train length, intermediate signals, mid-segment braking to a signal, junction geometry, direction-specific station/platform assignment, or passenger operations. Protected holds occur at the preceding station, so the model does not represent signal aspects or queueing locations between stations.

The model can be used without the GUI:

```python
from subway_analytics.track_simulator import Simulation

simulation = Simulation()
simulation.add_station("North Terminal", 0.0, 0.0)
simulation.add_station("Central", 400.0, 0.0)
simulation.add_station("South Terminal", 800.0, 0.0)
simulation.add_track("North Terminal", "Central")
simulation.add_track("Central", "South Terminal")
simulation.add_route("Example Line", ("North Terminal", "Central", "South Terminal"))
train = simulation.dispatch_train(
    "Example Line", speed=22.0, acceleration=0.8, braking=1.0, dwell_time=20.0
)
return_train = simulation.dispatch_train(
    "Example Line", speed=22.0, acceleration=0.8, braking=1.0,
    dwell_time=20.0, direction="reverse"
)

simulation.step(2.0)
print(train.x, train.current_speed)  # 1.6 metres and 1.6 m/s while accelerating

queue = simulation.start_dispatch_queue(
    "Example Line", interval=180.0, speed=22.0,
    acceleration=0.8, braking=1.0, dwell_time=20.0,
)
```

`Simulation.step(seconds)` requires a positive finite duration. Queue departure times are based on `Simulation.time`, not wall-clock time, so changing playback rate does not change headway. The visualizer's train arrows follow the geometric vector of the current route segment, while their offset lane is chosen by forward/reverse route order.

## Current limitations

- Acceleration and braking are constant-rate, idealized profiles; there are no jerk limits, grade/curve effects, vehicle length, or speed restrictions that vary along a track.
- The protected MVP guards only modeled directed station-to-station blocks and shared station resources; it is not full signal control or real-world safety. Permissive runs, manual dispatches, and frequency queues can still place trains on top of each other.
- The track drawing is a scaled schematic, not a geographic map; station positions are user-entered grid coordinates rather than GTFS shapes or surveyed locations.
- A route is one ordered path; trains can be dispatched in either direction, but there is no automatic turnback or repeated return service. The editor does not provide junction capacity or collision handling. To change a saved route order, clear it and build a replacement.
- Trains are removed at the opposite terminal after completing their selected direction; there are no passenger/platform operations, GTFS/GTFS-Realtime integration, timetable persistence, or export.
- The old `timetable_harmonics` spring-and-damper prototype is deprecated and retained separately as historical reference.