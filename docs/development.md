# Development

## Requirements

- Python 3.12+
- Node.js 20+
- pnpm 9+
- Optional: Docker, `bandit`, `ruff`

## Backend

```bash
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements-dev.txt
python3 -m pytest -q
```

`requirements-dev.txt` extends the runtime dependencies with pytest and the optional Bandit and
Ruff adapters. If a platform cannot install Bandit or Ruff, the app still works; those analyzers
are skipped.

Run the API:

```bash
uvicorn repo_doctor.main:app --reload --port 8000
```

Run the CLI:

```bash
python3 -m repo_doctor.cli scan ../samples/vulnerable-demo --offline
python3 -m repo_doctor.cli scan ../samples/vulnerable-demo --offline --format json --output /tmp/report.json
python3 -m repo_doctor.cli report <id> --format markdown
python3 -m repo_doctor.cli badge <id> --output badge.svg
```

## Frontend

```bash
cd frontend
pnpm install
pnpm typecheck
pnpm build
pnpm dev
```

Vite proxies `/api` and `/report` to `http://127.0.0.1:8000`.

If pnpm asks to approve `esbuild` build scripts, approve it once:

```bash
pnpm approve-builds esbuild
```

## Test coverage

| File | Focus |
|---|---|
| `test_sanitize.py` | Secret patterns, placeholders, redaction, fingerprints |
| `test_repository_manager.py` | URL parsing, traversal rejection, cleanup |
| `test_analyzers.py` | Real findings, score bounds, sorting, metrics, ignores |
| `test_health.py` | Weights, weighted score, grade thresholds |
| `test_reports.py` | Markdown/HTML/badge, escaping, no raw secrets |
| `test_fixes.py` | Static fixes, patch shape, local explanation |
| `test_cli.py` | CLI scan/report/badge, exit codes, Action outputs |
| `test_github_drafts.py` | Issue/PR draft formatting and redaction |
| `test_database.py` | Stored report roundtrip, TTL expiry and cleanup |
| `test_api.py` | Upload, storage, reports, fixes, GitHub guards (CI) |

The API test module skips itself when the host cannot import FastAPI/Pydantic. CI runs it on a
standard Python 3.12 environment.

## Adding an analyzer

1. Add a module under `backend/repo_doctor/`.
2. Return `{"score": int, "issues": list[Issue], "summary": str, ...}`.
3. Build issues with `make_issue()` so evidence is redacted and IDs are stable.
4. Add the analyzer to `orchestrator.scan_workspace`.
5. Add a health category or fold metrics into an existing one.
6. Add tests with a fixture that produces both positive and negative results.
7. Document the scoring contribution.

Never execute repository code. Never store a raw secret. Use limits for file reads and network
calls.

## Adding a frontend panel

- Add types to `src/types.ts`.
- Add API helpers to `src/api.ts`.
- Keep all dynamic text as React text nodes; never inject repository HTML.
- Reuse `ScoreGauge`, `SeverityPill`, `CodeBlock` and the existing card styles.
- Check keyboard operation and reduced-motion behavior.

## Code style

- Python: type hints, `from __future__ import annotations`, 100-column target.
- TypeScript: strict mode, no unused locals or parameters.
- Prefer small pure helpers for scoring and formatting.
- Keep user-facing strings specific and honest. Do not claim a check ran if it did not.

## Release checklist

- [ ] backend tests pass
- [ ] `pnpm typecheck` and `pnpm build` pass
- [ ] sample scan works offline and online
- [ ] no raw test secret appears in report/Markdown/HTML
- [ ] Docker image builds
- [ ] README, CHANGELOG and docs updated
- [ ] CI is green after push

## Stage-by-stage verification

The project was built in eight stages. Each stage can be checked independently:

| Stage | Run | Expected |
|---|---|---|
| 1. Dashboard shell | `cd frontend && pnpm dev` | Vite serves the landing page and scan form |
| 2. Repository scanner | `cd backend && python3 -m repo_doctor.cli scan ../samples/vulnerable-demo --offline` | Measured files, languages, frameworks and structure findings |
| 3. Analyzers | `python3 -m pytest tests/test_analyzers.py -q` | Real secrets, `eval`, `shell=True`, missing tests/CI/README detected |
| 4. Health score | `python3 -m pytest tests/test_health.py -q` | Weights total 100; weighted score and grades are deterministic |
| 5. AI and static fixes | `python3 -m pytest tests/test_fixes.py -q` | Static fixes work without a key; no raw secret appears |
| 6. Reports and GitHub drafts | `python3 -m pytest tests/test_reports.py tests/test_github_drafts.py -q` | Markdown/HTML/badge render; issue/PR drafts are redacted |
| 7. API, Docker and CI | `python3 -m pytest tests/test_api.py -q`; `cd frontend && pnpm build`; `docker compose build` | API routes pass, dashboard builds, image builds |
| 8. Release | push to `main` | CI, CodeQL and Docker jobs pass; tag `v1.0.0` |

Use the sample repository for analyzer work. It is intentionally unsafe: never deploy it, and
never replace it with real credentials.

To exercise the API locally on a platform where FastAPI cannot be installed, rely on CI for
`test_api.py` and use the CLI for the same analysis engines.
