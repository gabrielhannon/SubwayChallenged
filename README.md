# Subway Analytics

Boilerplate for future exploratory data analysis, optimization modeling, and mapping of subway transit data. The repository currently contains directory and configuration placeholders only; it does not download or process GTFS or GTFS-Realtime feeds, run analyses, solve optimization models, or generate maps.

## Repository layout

| Path | Purpose |
| --- | --- |
| `src/subway_analytics/` | Python package scaffold. `eda/`, `optimization/`, and `mapping/` are independent work areas; `GTFS/` is a placeholder for future feed-related work. |
| `configs/transit.example.toml` | Example, repository-relative paths for static GTFS, GTFS-Realtime, and data directories. |
| `data/raw/gtfs_static/` | Local static GTFS feeds. |
| `data/raw/gtfs_rt/` | Local GTFS-Realtime data. |
| `data/interim/` | Intermediate local data. |
| `data/processed/` | Processed local data. |
| `data/external/` | Other local input data. |
| `requirements/` | Reserved location for future dependency notes or files; dependencies are not defined here yet. |

The data directories contain `.gitkeep` placeholders so their structure is available in Git. The example configuration is illustrative and does not contain feed credentials or real feed locations.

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