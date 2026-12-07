# Changelog

All notable changes to this project are documented here. Format based on Keep a Changelog, versioned
with Semantic Versioning.

## [1.0.0] — 2026-12-07

### Added

- Real repository analysis for public GitHub URLs, ZIP uploads and local folders.
- Security, code quality, dependency, documentation, testing, structure and CI/CD analyzers.
- Weighted health score with category breakdown and evidence-backed findings.
- Secret detection with redaction and fingerprints; no raw secret in reports.
- OSV, PyPI and npm checks with offline mode.
- Optional Bandit and Ruff adapters.
- Static and consented AI fix suggestions with provider support.
- Shareable JSON, Markdown and self-contained HTML reports, plus SVG badges.
- README draft generation based on real project files.
- GitHub issue and pull-request drafts; confirmed issue creation when enabled.
- Premium React dashboard with charts, filters, issue drawer, fix review and share panels.
- FastAPI API, CLI, SQLite persistence, Docker image and compose file.
- Test suite, CI workflow, CodeQL workflow, Dependabot, action, docs and templates.

### Security

- Archive extraction limits and traversal protection.
- No repository code execution, no `git clone`, no install scripts.
- Rate limiting, concurrency limits and network timeouts.
- GitHub writes disabled by default.
