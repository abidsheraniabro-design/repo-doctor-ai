<div align="center">

# Repo Doctor AI

**A repository health scanner that tells the truth.**

Real static analysis for public GitHub repositories and ZIP uploads — security, code quality,
dependencies, documentation, tests and CI, combined into one transparent score.

[![CI](https://github.com/abidsheraniabro-design/repo-doctor-ai/actions/workflows/ci.yml/badge.svg)](https://github.com/abidsheraniabro-design/repo-doctor-ai/actions/workflows/ci.yml)
[![MIT License](https://img.shields.io/badge/license-MIT-5eead4.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/python-3.12%2B-3776ab.svg)](https://www.python.org/)
[![React 19](https://img.shields.io/badge/react-19-61dafb.svg)](https://react.dev/)
[![No code execution](https://img.shields.io/badge/repository%20code-never%20executed-5eead4.svg)](#security-model)

[Quick start](#quick-start) · [How it works](#how-it-works) · [API](docs/api.md) · [Security](docs/security.md) · [Contributing](CONTRIBUTING.md)

</div>

---

## What it is

Repo Doctor AI inspects the **contents** of a repository and produces a report you can act on:

- A weighted **health score** from 0–100 with a letter grade and category breakdown.
- **Concrete findings** with file, line, evidence, confidence and a recommended fix.
- A **README draft** built from the project's real manifests and structure.
- **AI-assisted or rule-based fix suggestions** as reviewable patches — never auto-applied.
- **Shareable HTML/Markdown reports** and a README badge.
- A **GitHub issue draft**, with optional confirmed issue creation when the server is configured.

Every displayed number is computed from the scanned files. There is no seeded demo report, no
hardcoded score, and no hidden fallback that invents results. If an analyzer cannot run, the report
says it is partial.

## Why it is different

| Typical “score” tools | Repo Doctor AI |
|---|---|
| Show a hardcoded sample report | Scans the real archive and returns measured results |
| Execute repository code or install scripts | Downloads an archive, never clones or runs code |
| Print a leaked secret in the UI | Stores a fingerprint and a redacted label only |
| Treat every regex hit as a confirmed vulnerability | Labels findings `confirmed` or `potential` |
| Require an LLM key to work | Full static analysis and rule-based fixes without any key |
| Push fixes automatically | Produces diffs and drafts for a human to review |
| Hide how the score is calculated | Publishes weights, category scores and evidence |

## Features

- **Security analyzer** — provider-specific credential patterns, sensitive files, dangerous
  execution patterns, unsafe deserialization, disabled TLS verification, plus optional Bandit.
- **Code quality analyzer** — Python AST complexity, long functions and files, mutable defaults,
  unused imports, excessive parameters, JavaScript/TypeScript import and debug checks, duplicate
  blocks, plus optional Ruff rules.
- **Dependency analyzer** — npm/PyPI inventory, exact versions from lockfiles, OSV advisory
  lookups, outdated releases from registries and likely-unused runtime packages.
- **Documentation analyzer** — README section coverage, install/usage commands, license,
  examples, screenshots, badges and a project-specific README draft.
- **Testing analyzer** — test file ratio, framework detection, coverage config, tests-in-CI and
  sizable modules without a matching test file.
- **CI/CD analyzer** — workflow detection, test/lint/build/security steps, caching, matrix,
  Dependabot and Dockerfile hygiene.
- **Health score engine** — fixed weights, per-category summaries, deterministic grade thresholds.
- **AI engine** — OpenAI, Gemini, Anthropic or local Ollama; strict consent; redacted snippets;
  deterministic static fallbacks.
- **GitHub integration** — issue/PR drafts by default; issue creation requires a server token,
  write flag and confirmed action.
- **Report generator** — self-contained HTML, Markdown, JSON and SVG badge; 30-day share links.
- **Premium dashboard** — responsive React + TypeScript + Tailwind interface with Recharts,
  accessible filters, an issue drawer, fix review and share/GitHub panels.

## Installation

Requirements: **Python 3.12+**, **Node.js 20+** and **pnpm 9+** for local development, or Docker.

## Quick start

### Docker (recommended)

```bash
git clone https://github.com/abidsheraniabro-design/repo-doctor-ai.git
cd repo-doctor-ai
docker compose up --build
```

Open <http://localhost:8000>. The dashboard and API run from one container. Reports are stored in
`./data`.

### Local development

Requirements: **Python 3.12+**, **Node.js 20+** and **pnpm 9+**.

```bash
# Backend
cd backend
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
uvicorn repo_doctor.main:app --reload

# Frontend (second terminal)
cd frontend
pnpm install
pnpm dev
```

The Vite dev server runs at <http://localhost:5173> and proxies `/api` to port 8000.

### CLI

```bash
cd backend
python3 -m repo_doctor.cli scan ../samples/vulnerable-demo --offline
python3 -m repo_doctor.cli scan https://github.com/owner/repository --format markdown --output report.md
python3 -m repo_doctor.cli scan ./repository.zip --format html --output report.html
```

The sample repository is intentionally unhealthy and contains fabricated credentials. It exists to
exercise the analyzers — never deploy it.

## How it works

```text
GitHub URL ──► tarball (no git clone) ─┐
ZIP upload  ──► validated extraction ──┼──► isolated temp workspace
Local path  ──► bounded file walk ─────┘             │
                                                     ▼
                         ┌───────────────────────────────────────────┐
                         │ structure · security · quality · deps     │
                         │ documentation · testing · CI/CD           │
                         └──────────────────┬────────────────────────┘
                                            ▼
                              weighted health score engine
                                            ▼
                        ┌───────────────────┴────────────────────┐
                        │ SQLite report · HTML/MD · badge        │
                        │ README draft · fixes · GitHub drafts   │
                        └────────────────────────────────────────┘
```

The analysis core is dependency-free Python. FastAPI/Pydantic are only the API layer, so the same
engines power the dashboard, CLI and tests.

- [Architecture](docs/architecture.md)
- [Scoring model](docs/scoring.md)
- [Security model](docs/security.md)
- [AI consent and providers](docs/ai.md)
- [GitHub integration](docs/github-integration.md)
- [API reference](docs/api.md)
- [Deployment](docs/deployment.md)
- [Development, testing and stage-by-stage verification](docs/development.md)

## Scoring

| Category | Weight |
|---|---:|
| Security | 24% |
| Code quality | 18% |
| Documentation | 14% |
| Testing | 14% |
| Dependencies | 10% |
| Project structure | 8% |
| CI/CD | 7% |
| Maintainability | 5% |

The overall score is the weighted average of the eight category scores. Grades are `A` ≥ 90,
`B` ≥ 80, `C` ≥ 70, `D` ≥ 60, and `F` below 60. Category scoring details are in
[docs/scoring.md](docs/scoring.md).

## Security model

- Repositories are downloaded as **tarballs** and unpacked into a temporary workspace. There is no
  `git clone`, so Git hooks, submodules and repository configuration never run.
- Repository code and install scripts are **never executed**. Optional Bandit/Ruff binaries are
  installed by the operator, not by the repository.
- Archive entries are path-checked. Absolute paths, `..`, symlinks, hard links, devices and
  encrypted ZIPs are skipped or rejected.
- Uploads, downloads, file counts, file sizes, uncompressed size, package count and network
  timeouts are bounded.
- Credential-shaped values are redacted before storage and rendering. Reports contain a
  fingerprint and pattern name, not the value.
- GitHub writes are disabled by default and require `GITHUB_TOKEN`, `RD_GITHUB_WRITE=true` and an
  explicit confirmed request.
- No private code is sent to an AI provider unless the server has a provider configured **and** the
  caller grants consent. Snippets are redacted first.

Read the full [security model](SECURITY.md) and [threat notes](docs/security.md).

## Configuration

Copy `.env.example` to `.env` and set only what you need.

| Variable | Default | Purpose |
|---|---|---|
| `RD_DB_PATH` | `./data/repo_doctor.db` | SQLite report database |
| `RD_TEMP_ROOT` | `./data/workspaces` | Isolated scan workspaces |
| `RD_PUBLIC_BASE_URL` | request origin | Public URL used in badges and share links |
| `RD_CORS_ORIGINS` | localhost origins | Comma-separated browser origins |
| `RD_MAX_UPLOAD_BYTES` | `52428800` | ZIP upload limit |
| `RD_MAX_DOWNLOAD_BYTES` | `62914560` | GitHub tarball limit |
| `RD_MAX_UNCOMPRESSED_BYTES` | `188743680` | Extracted archive limit |
| `RD_MAX_FILES` | `4000` | Maximum files extracted |
| `RD_MAX_SCAN_SECONDS` | `150` | Scan budget |
| `RD_OFFLINE` | `false` | Skip PyPI/npm/OSV lookups |
| `RD_AI_PROVIDER` | empty | `openai`, `gemini`, `anthropic` or `ollama` |
| `RD_AI_MODEL` | provider default | Model override |
| `RD_AI_BASE_URL` | provider default | OpenAI-compatible endpoint |
| `OPENAI_API_KEY` / `GEMINI_API_KEY` / `ANTHROPIC_API_KEY` | empty | Provider keys |
| `GITHUB_TOKEN` | empty | Optional read token and issue-write token |
| `RD_GITHUB_WRITE` | `false` | Enable confirmed issue creation |
| `RD_SCAN_TTL_DAYS` | `30` | Share-link lifetime |
| `RD_ALLOW_SELF_SCAN` | `false` | Enable `/api/scan/self` (disabled by default) |

## API

| Method | Path | Purpose |
|---|---|---|
| `GET` | `/api/health` | Liveness |
| `GET` | `/api/config` | Public capabilities and limits |
| `POST` | `/api/scan/url` | Scan a public GitHub URL |
| `POST` | `/api/scan/upload` | Scan a ZIP upload |
| `POST` | `/api/scan/self` | Scan this deployment's source |
| `GET` | `/api/scans/{id}` | Full JSON report |
| `GET` | `/api/scans/{id}/markdown` | Markdown report |
| `GET` | `/api/scans/{id}/html` | Self-contained HTML report |
| `GET` | `/api/scans/{id}/badge.svg` | SVG health badge |
| `GET` | `/api/scans/{id}/badge` | Badge markdown and URLs |
| `GET` | `/api/scans/{id}/readme` | Generated README draft |
| `POST` | `/api/scans/{id}/fixes` | Static or consented AI fixes |
| `GET` | `/api/scans/{id}/patch` | Combined static patch |
| `POST` | `/api/scans/{id}/explain` | Local finding explanation |
| `GET` | `/api/scans/{id}/github/issue` | Issue draft |
| `POST` | `/api/scans/{id}/github/issue` | Create issue (confirmation required) |
| `GET` | `/api/scans/{id}/github/pr-draft` | Pull request draft |

Interactive docs: <http://localhost:8000/api/docs>. Full request/response examples are in
[docs/api.md](docs/api.md).

## Testing

```bash
cd backend
pip install -r requirements-dev.txt
python3 -m pytest -q

cd ../frontend
pnpm typecheck
pnpm build
```

The suite covers redaction, archive traversal protection, analyzer accuracy on the vulnerable
sample, score weights, report escaping, static fixes and the API. See
[docs/development.md](docs/development.md).

## Docker

```bash
docker build -t repo-doctor-ai .
docker run --rm -p 8000:8000 -v "$PWD/data:/app/data" repo-doctor-ai
```

For production, run behind TLS, set `RD_PUBLIC_BASE_URL`, restrict CORS, keep the data volume
private, and configure GitHub/AI credentials only if you need those features. See
[docs/deployment.md](docs/deployment.md).

## Limitations

- Static analysis has false positives and false negatives. Every finding should be reviewed.
- Vulnerability and outdated-package checks require network access; offline scans say so.
- Deep framework-specific analysis is limited. Python and JavaScript/TypeScript have the strongest
  quality checks today.
- OSV and package-registry availability affects dependency results; failures degrade to “unknown”,
  not invented data.
- The SQLite store is designed for a single instance. Use PostgreSQL for horizontal scale.
- The GitHub Action and API create **drafts** by design. Automatic mass remediation is out of scope.

## Contributing

Contributions are welcome. Read [CONTRIBUTING.md](CONTRIBUTING.md) and
[CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md), then open a focused pull request with tests.

Security reports should follow [SECURITY.md](SECURITY.md), not a public issue with a live secret.

## License

[MIT](LICENSE) © 2026 Abid Sherani
