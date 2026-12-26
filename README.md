# Subway Analytics

> **Deprecated prototype:** `timetable_harmonics` is a historical spring-and-damper experiment, not the active train simulator. The station-based route simulator is in `subway_analytics.track_simulator`.

Boilerplate for exploratory data analysis, optimization modeling, and mapping of subway transit data, with a station-based 2D track simulator as the current prototype direction. The repository does not download or process GTFS or GTFS-Realtime feeds, run analyses, solve optimization models, or generate maps.

## Repository layout

| Path | Purpose |
| --- | --- |
| `src/subway_analytics/` | Python package scaffold. `eda/`, `optimization/`, and `mapping/` are independent work areas; `GTFS/` is a placeholder for future feed-related work. |
| `src/subway_analytics/track_simulator/` | Editable 2D station-route model and Tkinter track builder. |
| `src/subway_analytics/timetable_harmonics/` | Deprecated one-dimensional spring-and-damper experiment retained as historical reference. |
| `configs/transit.example.toml` | Example, repository-relative paths for static GTFS, GTFS-Realtime, and data directories. |
| `data/raw/gtfs_static/` | Local static GTFS feeds. |
| `data/raw/gtfs_rt/` | Local GTFS-Realtime data. |
| `data/interim/` | Intermediate local data. |
| `data/processed/` | Processed local data. |
| `data/external/` | Other local input data. |
| `requirements/` | Reserved location for future dependency notes or files; dependencies are not defined here yet. |
| `docs/track-simulator.md` | Route model, movement rules, controls, and current limitations. |
| `docs/timetable-harmonics.md` | Deprecated physics assumptions and limitations for the historical spring-and-damper experiment. |
| `src/subway_analytics/timetable_harmonics/visualizer.py` | Deprecated Tkinter viewer for the historical spring-linked train model. |

The data directories contain `.gitkeep` placeholders so their structure is available in Git. The example configuration is illustrative and does not contain feed credentials or real feed locations.

## Run the 2D track simulator

Use Python 3.10 or later with Tcl/Tk. From the repository root on macOS or Linux, launch the visualizer with:

```bash
PYTHONPATH=src python3 -m subway_analytics.track_simulator.visualizer
```

On Windows PowerShell, set `$env:PYTHONPATH = "src"` and run `python -m subway_analytics.track_simulator.visualizer`.

Click **New route**, place at least two stations on the map in travel order, then click **Finish route**; the first and last stations are terminals. Select a route, set train speed and intermediate-station dwell time, and click **Dispatch train**. **Run**, **Pause**, and **Step** advance the simulation; **Reset trains** returns dispatched trains to their origins, and **Clear trains** removes services while preserving routes. **Add sample route** offers a ready-made line to try. The canvas scale is 10 pixels per metre. See [`docs/track-simulator.md`](docs/track-simulator.md) for movement semantics and limitations.

The earlier spring-and-damper experiment is retained but deprecated. Its old launch instructions remain in [`docs/timetable-harmonics.md`](docs/timetable-harmonics.md); it does not model routes or stations.

## Local data and secrets

Keep actual or generated feeds, datasets, and credentials out of version control. The repository's `.gitignore` excludes files placed in the raw-feed, interim, processed, and external data directories while allowing their `.gitkeep` placeholders to remain tracked. Store any sensitive local settings outside committed files; never add tokens, passwords, or private feed URLs to the example configuration or a pull request.

## Contributing

The existing Git remote is `origin`, pointing to `https://github.com/gabrielhannon/SubwayChallenged`. Use a feature branch and a pull request targeting `main` for changes:

1. Update your local `main` branch: `git switch main` followed by `git pull origin main`.
2. Create a focused branch, for example: `git switch -c docs/update-onboarding`.
3. Make and review your changes. Keep local data and secrets out of the changeset.
4. Commit with a clear message, then push the branch: `git push -u origin docs/update-onboarding` (replace the example branch with yours).
5. Open a pull request against `main`, explain the change, and report relevant validation. Address review feedback before merging.

Do not push directly to `main` for routine changes. Use issues and pull requests to discuss and review work. A GitHub Projects board link will be added here after the board is created and linked to this repository.