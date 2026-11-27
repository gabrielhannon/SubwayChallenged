---
sessionId: session-261127-145508-wdb9
---

# Requirements

### Overview & Goals
Prepare the existing `SubwayChallenged` repository for team collaboration and connect its future EDA, optimization, and mapping work to a GitHub Projects board. The local checkout already has `origin` configured, so the plan should build on that connection rather than recreate it.

### Scope
- Document the repository layout, local data handling, and branch / pull-request workflow.
- Add GitHub issue and pull-request templates plus lightweight continuous integration checks.
- Create or link a GitHub Projects board to the existing repository, with simple status tracking and work-area labels.
- Keep the existing source and data scaffold intact; do not implement GTFS processing, analysis, optimization, mapping, or add real feeds, secrets, or application dependencies.

# Technical Design

### Current Implementation
The repository is a clean Git worktree on `main`; `origin` already points to `https://github.com/gabrielhannon/SubwayChallenged`. The existing scaffold contains `src/subway_analytics/` packages, `configs/transit.example.toml`, `data/` placeholders, `requirements/.gitkeep`, and a `.gitignore` that excludes local feed contents. There is no `README.md`, `.github/` directory, issue / pull-request template, or CI workflow. `src/subway_analytics/GTFS/GTFSImport.py` currently only imports `pandas` and `numpy`, while `pyproject.toml` declares no dependencies.

### Key Decisions
- Retain the existing GitHub remote; do not recreate the repository, alter its remote URL, or push data as part of the plan.
- Keep repository guidance and collaboration metadata in `README.md` and `.github/`; use GitHub Issues and pull requests as the trackable work items.
- Link a GitHub Projects board to the existing repository. Use a small status flow (`Backlog`, `Ready`, `In progress`, `Done`) and labels for `eda`, `optimization`, `mapping`, and `infrastructure` so the board reflects the current package boundaries.
- Make CI limited to Python syntax compilation and TOML parsing. Do not install or import application code until its dependencies and packaging configuration are defined.
- Keep data files and credentials out of GitHub; preserve the current `.gitignore` behavior and use only example paths.

```mermaid
graph LR
  D[Developers] --> R[GitHub repository]
  R --> A[GitHub Actions]
  R --> I[Issues and pull requests]
  I --> P[GitHub Projects board]
```

### File Structure
- `README.md` — repository purpose, current directory map, safe data-handling guidance, existing remote, and branch / pull-request workflow; include the Projects board link after it is created.
- `.github/ISSUE_TEMPLATE/` — structured bug and work-request forms with work-area labels.
- `.github/PULL_REQUEST_TEMPLATE.md` — concise change summary and validation checklist.
- `.github/workflows/ci.yml` — pull-request and `main` checks for syntax and TOML validity, without installing application dependencies.
- GitHub-hosted Projects board — linked to `gabrielhannon/SubwayChallenged`; this is configured on GitHub rather than stored as a repository file.
- Existing `pyproject.toml`, package stubs, configuration, data placeholders, and `.gitignore` remain unchanged unless CI validation exposes a directly necessary configuration issue.

# Testing

### Validation Approach
- Confirm the GitHub Actions workflow runs for pull requests and pushes to `main`, and passes its syntax and TOML checks on the current scaffold.
- Verify the issue forms and pull-request template are valid GitHub metadata and point contributors toward the correct work areas.
- Confirm real or generated data remains ignored and the committed `.gitkeep` files remain trackable.
- Verify the Projects board is linked to `gabrielhannon/SubwayChallenged`, the documented board URL resolves, and its status flow and labels are available.

### Constraints
- Do not run application imports or package-install tests in CI while `pandas` and `numpy` are undeclared and the GTFS file has no implementation to validate.

# Delivery Steps

### ✓ Step 1: Add repository onboarding and contribution guidance
`README.md` explains what the scaffold contains and how contributors should work with the existing GitHub repository.
- Document the current `src/`, `configs/`, `data/`, and `requirements/` layout and clarify that the EDA, optimization, and mapping packages are placeholders.
- Explain that actual feeds, generated datasets, and secrets must stay out of version control; retain the existing `.gitignore` policy.
- Describe a basic branch, commit, push, and pull-request workflow using the already configured `origin` remote.

### * Step 2: Add GitHub issue and pull-request conventions
The repository contains structured issue forms and a pull-request checklist aligned with its work areas.
- Create repository labels for EDA, optimization, mapping, and infrastructure before referencing them in issue forms.
- Add bug-report and work-request forms under `.github/ISSUE_TEMPLATE/` that apply the matching work-area labels.
- Add `.github/PULL_REQUEST_TEMPLATE.md` with a change summary, validation notes, and a reminder not to include feed data or secrets.
- Keep templates focused on planning and scaffold contributions; do not require application behavior that does not exist yet.

### Stage 3: Link a GitHub Projects board to the repository
A GitHub Projects board tracks issues and pull requests for the subway analytics work areas.
- Create or link a board for `gabrielhannon/SubwayChallenged` using the GitHub account's available permissions.
- Configure `Backlog`, `Ready`, `In progress`, and `Done` statuses, with board views or filters based on the repository's work-area labels.
- Add existing relevant issues without inventing implementation tasks, and document the resulting board URL in `README.md`.

### Stage 4: Add lightweight GitHub Actions validation
Pull requests and pushes to `main` receive basic automated checks without pretending the application is ready to build or run.
- Add `.github/workflows/ci.yml` to run on pull requests and pushes to `main` with a supported Python version.
- Check Python syntax compilation and parse `pyproject.toml` plus `configs/transit.example.toml` using standard-library tooling.
- Confirm the workflow does not download, expose, or upload transit data and does not import the undeclared application dependencies.