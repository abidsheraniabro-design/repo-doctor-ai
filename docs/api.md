# API reference

Base URL: `http://localhost:8000`. Interactive OpenAPI docs: `/api/docs`.

All endpoints return JSON unless noted. Errors use FastAPI's `{"detail": "..."}` shape. Responses are
rate limited to 30 requests per minute per client per process.

## `GET /api/health`

```json
{ "status": "ok", "name": "Repo Doctor AI", "version": "1.0.0", "time": "..." }
```

## `GET /api/config`

```json
{
  "name": "Repo Doctor AI",
  "version": "1.0.0",
  "ai": {
    "enabled": false,
    "provider": "disabled",
    "model": "",
    "consent_required": true,
    "message": "No AI key configured. Static analysis and rule-based fixes still work."
  },
  "limits": {
    "max_upload_mb": 50,
    "max_files": 4000,
    "max_scan_seconds": 150,
    "report_ttl_days": 30,
    "max_concurrent_scans": 2
  },
  "github_write_enabled": false,
  "github": {
    "token_configured": false,
    "write_enabled": false,
    "drafts_available": true,
    "message": "Drafts only. ..."
  },
  "supported_sources": ["github", "upload"]
}
```

## `POST /api/scan/url`

```json
{ "url": "https://github.com/owner/repository", "branch": "main" }
```

Returns a `ScanReport`. `branch` may be empty for the default branch.

## `POST /api/scan/upload`

`multipart/form-data` with one file field named `file`. The archive must be a valid `.zip` under the
configured upload limit.

```bash
curl -F "file=@repository.zip" http://localhost:8000/api/scan/upload
```

## `POST /api/scan/self`

Scans this deployment's own source tree. Disabled by default; set `RD_ALLOW_SELF_SCAN=true` to enable it.

## `GET /api/scans/{id}`

Returns the stored `ScanReport`. Reports expire after the configured TTL.

```json
{
  "id": "Xh3...",
  "created_at": "2026-12-07T09:36:54+00:00",
  "repo": {
    "owner": "acme",
    "name": "api",
    "full_name": "acme/api",
    "url": "https://github.com/acme/api",
    "branch": "main",
    "source": "github"
  },
  "overall": 72,
  "grade": "C",
  "verdict": "Needs attention in a few areas",
  "categories": [
    {
      "key": "security",
      "label": "Security",
      "score": 64,
      "weight": 24,
      "summary": "1 high-severity security finding.",
      "metrics": { "critical": 0, "high": 1, "bandit": false }
    }
  ],
  "issues": [
    {
      "id": "security:hardcoded-credential-like-assignment:app-py:9",
      "category": "security",
      "severity": "high",
      "title": "Hardcoded credential-like assignment",
      "description": "A literal secret, token or password appears to be assigned directly in source. The value is redacted.",
      "remediation": "Move the value into an environment variable or secret manager...",
      "file": "app.py",
      "line": 9,
      "evidence": "Value withheld · sha256:...",
      "confidence": "potential",
      "tags": ["secret", "hardcoded-credential"],
      "meta": { "kind": "generic-credential", "fingerprint": "..." },
      "snippet": ""
    }
  ],
  "metrics": {
    "files_scanned": 24,
    "source_files": 12,
    "test_files": 2,
    "total_lines": 1520,
    "languages": { "Python": 1400, "JavaScript": 120 },
    "frameworks": ["FastAPI", "pytest"],
    "functions": 88,
    "duplicated_lines": 0,
    "packages": 6,
    "vulnerabilities": 0,
    "duration_ms": 2100,
    "offline": false
  },
  "readme": { "markdown": "...", "coverage": { "installation": true }, "generated_by": "template" },
  "analysis_flags": { "errors": {}, "bandit": true, "weights": { "security": 24 } },
  "scanner_version": "1.0.0",
  "score_version": "1.0.0",
  "disclaimer": "Static analysis can produce false positives..."
}
```

## `GET /api/scans/{id}/markdown`

Returns `text/markdown` as a download. Contains the category table, grouped findings, badge snippet
and share link.

## `GET /api/scans/{id}/html`

Returns a self-contained HTML report. No external JavaScript, CSS, fonts or images are required.
Safe for sharing as a file.

## `GET /api/scans/{id}/badge.svg`

Returns an SVG badge. Cacheable for five minutes.

## `GET /api/scans/{id}/badge`

```json
{
  "markdown": "[![Repo Health: 72/100](https://.../badge.svg)](https://.../report/ID)",
  "url": "https://.../api/scans/ID/badge.svg",
  "report_url": "https://.../report/ID"
}
```

## `GET /api/scans/{id}/readme`

Returns the generated README draft as Markdown, or `404` if none exists.

## `POST /api/scans/{id}/fixes`

```json
{ "consent": false }
```

Returns:

```json
{
  "scan_id": "...",
  "provider": "static",
  "model": "",
  "used_ai": false,
  "consent": false,
  "generated_at": "...",
  "fixes": [
    {
      "issue_id": "...",
      "title": "Remove the credential from git and load it from the environment",
      "explanation": "Rotate the credential first...",
      "patch": "diff --git ...",
      "language": "diff",
      "risk": "high",
      "source": "static"
    }
  ],
  "notes": ["No AI provider configured. These fixes come from local rules."]
}
```

## `GET /api/scans/{id}/patch`

Combined static patch as `text/x-patch` (download). Returns `404` if no fix produced a patch.

## `POST /api/scans/{id}/explain`

```json
{ "issue_id": "security:..." }
```

Returns a deterministic explanation. This endpoint never calls an AI provider.

## `GET /api/scans/{id}/github/issue`

Returns an issue draft plus `write_enabled`.

## `POST /api/scans/{id}/github/issue`

```json
{ "confirm": true }
```

Requires a GitHub-sourced report, `GITHUB_TOKEN`, `RD_GITHUB_WRITE=true` and `confirm=true`.
Returns the created issue number and URL.

## `GET /api/scans/{id}/github/pr-draft`

Returns a PR body, branch suggestion and combined static patch. It does not create a PR.

## `GET /api/latest?full_name=owner/repo`

Returns the newest non-expired report for a repository, or `404`.

## Status codes

| Code | Meaning |
|---|---|
| `200` | Success |
| `400` | Invalid URL, branch, archive or request |
| `403` | Disabled write, missing confirmation or rejected token |
| `404` | Report/finding/repository not found |
| `413` | Upload too large |
| `429` | Per-minute rate limit exceeded |
| `500` | Report storage failed |
| `502` | External scan failure |
