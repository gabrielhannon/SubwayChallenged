---
sessionId: session-261127-145508-wdb9
---

# Requirements

### Overview & Goals
Create a lightweight boilerplate directory structure for future exploratory analysis, optimization modeling, and mapping of a subway system using static GTFS and GTFS-RT data.

### Scope
- Add package and data directories, empty package initializers, minimal TOML configuration, and a reserved requirements location.
- Keep EDA, optimization, and mapping as independent work areas using shared data folders.
- Do not implement GTFS processing, analysis, optimization, mapping, tests, or include real data or secrets.

# Technical Design

### Current Implementation
The repository contains only JetBrains `.idea` metadata. `PythonProject.iml` identifies a Python module with an inherited SDK, but there are no source files, packaging configuration, tests, or project conventions to extend.

### Key Decisions
- Use a `src/` layout with separate `eda`, `optimization`, and `mapping` packages; keep them as empty structural placeholders rather than implementing workflows.
- Retain the selected `uv` workflow and keep minimal project metadata and dependency declarations in `pyproject.toml`. Reserve `requirements/` for future exported or compatibility requirement files to avoid maintaining duplicate dependency lists now.
- Represent data locations with placeholders only; keep real feeds, generated data, and secrets out of version control.

```mermaid
graph LR
  S[Static GTFS] --> D[Shared data folders]
  R[GTFS-RT] --> D
  D --> E[EDA package]
  D --> O[Optimization package]
  D --> M[Mapping package]
```

### File Structure
- `pyproject.toml` — minimal project metadata and the `uv`-managed dependency source; omit test/lint tool configuration and domain dependencies.
- `src/subway_analytics/__init__.py` — empty package initializer.
- `src/subway_analytics/eda/__init__.py`, `src/subway_analytics/optimization/__init__.py`, and `src/subway_analytics/mapping/__init__.py` — empty workflow package initializers.
- `configs/transit.example.toml` — example path settings for static GTFS, GTFS-RT, and the local data directories, without credentials.
- `requirements/.gitkeep` — reserved location for future exported or compatibility requirements files; no duplicate dependency lists yet.
- `data/raw/gtfs_static/`, `data/raw/gtfs_rt/`, `data/interim/`, `data/processed/`, and `data/external/` — empty data locations, each retained with a placeholder.
- `.gitignore` — exclude local feed contents and generated artifacts while retaining structural placeholders and example configuration.

# Delivery Steps

### ✓ Step 1: Create the directory and package skeleton
The repository has the agreed independent workflow packages and clearly separated data locations, with no domain implementation.
- Add `src/subway_analytics/` and empty initializers for the package root and its `eda`, `optimization`, and `mapping` subpackages.
- Add raw static-GTFS and GTFS-RT directories, plus interim, processed, and external data directories with placeholders.
- Add the reserved `requirements/` directory without selecting or duplicating dependencies.

### ✓ Step 2: Add minimal project and configuration TOML files
The skeleton has only the TOML boilerplate needed to identify the project and show where local transit data paths belong.
- Add a minimal `pyproject.toml` compatible with the selected `uv` workflow; keep dependencies empty until implementation choices are made.
- Add `configs/transit.example.toml` with illustrative static-feed, realtime-feed, and data-directory paths, containing no secrets.
- Add a minimal `.gitignore` to keep local data and generated files out of version control while preserving placeholders.