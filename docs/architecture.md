# Architecture

Repo Doctor AI has three layers:

1. **Dependency-free analysis core** (`backend/repo_doctor/`) — scanning, analyzers, scoring,
   reports, fixes and GitHub drafts.
2. **FastAPI API layer** (`backend/repo_doctor/main.py`) — transport, validation, persistence,
   concurrency, rate limiting and static asset serving.
3. **React dashboard** (`frontend/`) — a single-page client that consumes the JSON API.

The CLI imports the same core, so a finding behaves identically in the UI and the terminal.

## Request flow

```text
POST /api/scan/url | /api/scan/upload | /api/scan/self
        │
        ├─ validate request / size / rate limit
        ├─ acquire scan slot (RD_MAX_CONCURRENT_SCANS)
        ├─ run scan in a worker thread
        │     ├─ repository_manager: download or unpack into a temp workspace
        │     ├─ repository_scanner: build a file snapshot and structure metrics
        │     ├─ security_analyzer
        │     ├─ code_quality_analyzer
        │     ├─ dependency_analyzer       (OSV, PyPI, npm when online)
        │     ├─ documentation_analyzer
        │     ├─ testing_analyzer
        │     ├─ cicd_analyzer
        │     ├─ health_score_engine
        │     ├─ report_generator (README draft is produced by documentation analyzer)
        │     └─ sanitize + redact
        ├─ persist the JSON report in SQLite with a random ID and TTL
        └─ return the report
```

The temporary workspace is removed in a `finally` block, including on failure.

## Modules

| Module | Responsibility |
|---|---|
| `config.py` | Environment-driven settings and safe defaults |
| `models.py` | Framework-free dataclasses for reports, issues, fixes and drafts |
| `schemas.py` | Pydantic request/response models for the API only |
| `sanitize.py` | Secret patterns, placeholder detection, redaction, fingerprints |
| `utils.py` | Bounded file walking, text reading, issue construction, deduplication |
| `repository_manager.py` | URL validation, GitHub tarball download, safe archive extraction |
| `repository_scanner.py` | File inventory, language/framework detection, project structure checks |
| `security_analyzer.py` | Credential-shaped strings, sensitive files, dangerous patterns, Bandit |
| `code_quality_analyzer.py` | Python AST checks, JS/TS checks, duplication, optional Ruff |
| `dependency_analyzer.py` | Manifest parsing, lockfile reads, OSV batch queries, registry versions |
| `documentation_analyzer.py` | README checks and README draft generation |
| `testing_analyzer.py` | Test inventory, frameworks, coverage config, CI test detection |
| `cicd_analyzer.py` | Workflow inspection and Dockerfile checks |
| `health_score_engine.py` | Weights, category assembly, grades, issue ordering |
| `ai_engine.py` | Provider clients, consent boundary, static fix templates |
| `github_integration.py` | Issue/PR drafts and confirmed issue creation |
| `report_generator.py` | Markdown, self-contained HTML and SVG badges |
| `orchestrator.py` | Builds a workspace, runs analyzers, combines and persists |
| `main.py` | FastAPI routes, limits, static dashboard, security headers |
| `cli.py` | Terminal commands for scan, report, badge, cleanup and serve |
| `database.py` | SQLite schema, TTL cleanup and report lookup |

## Data model

A `ScanReport` contains:

- `repo`: owner, name, URL, branch, source and optional metadata
- `overall`, `grade`, `verdict`
- `categories`: eight weighted `CategoryScore` entries
- `issues`: sorted `Issue` records with evidence, confidence and remediation
- `metrics`: measured counts, languages, frameworks, duration and offline flag
- `readme`: generated draft and section coverage
- `analysis_flags`: analyzer failures, weights, issue counts and tool availability

`jsonable()` converts dataclasses and datetimes to JSON-safe structures. Reports are stored as JSON
in SQLite, so later reads never re-run analysis.

## Workspaces

Remote repositories are fetched from `https://codeload.github.com/{owner}/{repo}/tar.gz/{ref}`.
This avoids `git clone`, Git hooks, submodules and repository configuration. ZIP uploads are handled
by the same extraction boundary.

Rejected or skipped archive content:

- absolute paths and drive-letter paths
- `..` components and NUL bytes
- symlinks, hard links, devices and directories in tar archives
- encrypted ZIP entries
- files above `RD_MAX_FILE_BYTES`
- archives above the declared download/upload limits
- extracted totals above `RD_MAX_UNCOMPRESSED_BYTES` or `RD_MAX_FILES`
- ignored dependency/build/cache directories

## Concurrency and limits

- Scans run in a thread pool so the event loop stays responsive.
- A semaphore limits concurrent scans (`RD_MAX_CONCURRENT_SCANS`, default 2).
- A lightweight per-client rate limiter allows 30 API requests per minute per process.
- Network clients have explicit connect/read/overall timeouts.
- OSV is queried in one batch; registry lookups use a small thread pool and a one-hour cache.

For multi-instance deployments, replace the in-memory limiter with Redis and move the report store
to PostgreSQL. See [deployment.md](deployment.md).

## Failure behavior

Each analyzer runs behind a guard. If one fails, the report is still returned with:

- that category at a neutral score,
- an info finding explaining the partial report,
- the analyzer name recorded in `analysis_flags.errors`.

Dependency network failures return “unknown”, never fabricated versions. The report is marked
`offline` when network checks were disabled.

## Why the core has no Pydantic dependency

The API uses Pydantic schemas, but analyzers use dataclasses. This keeps the CLI and tests runnable
on systems where compiled Pydantic cores are unavailable, and prevents API-layer types from leaking
into the analysis logic.
