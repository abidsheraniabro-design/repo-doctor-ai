# Security model and threat notes

## Goals

1. Analyze untrusted repositories without executing them.
2. Never persist or display raw credential values.
3. Keep optional AI and GitHub writes behind explicit consent/configuration.
4. Fail safely and visibly.

## Threat model

### Malicious archive

**Risks:** path traversal, symlink escape, zip bombs, decompression bombs, absolute paths,
device files, huge file counts, encrypted content.

**Controls:**

- GitHub content is downloaded as a tarball, never cloned.
- Extraction uses allow-list metadata: only regular files.
- `..`, absolute paths, drive letters and NUL bytes are rejected.
- symlinks, hard links and devices are not extracted.
- encrypted ZIP entries are rejected.
- per-file, total-uncompressed and file-count limits are enforced.
- files are written with a resolved-path prefix check.
- workspaces live under a dedicated temp root and are deleted in `finally`.

### Repository code execution

**Risk:** running tests, install scripts, package managers or build tools from an untrusted repo.

**Control:** Repo Doctor never executes repository code or install scripts. Optional Bandit/Ruff
processes are operator-installed tools that parse source; they are not supplied by the repository.

### Secret exposure

**Risk:** a report, log or AI prompt leaks a committed credential.

**Controls:**

- credential patterns are detected before report assembly;
- the value is replaced with a SHA-256 fingerprint and pattern name;
- generic assignments are redacted in evidence;
- HTML output escapes all dynamic text;
- GitHub issue/PR drafts pass through redaction;
- AI prompts are redacted and truncated;
- tests assert that known sample secrets never appear in serialized reports, Markdown or HTML.

Sensitive files such as `.env` and private keys are reported by presence only; their contents are
not copied into the report.

### SSRF / arbitrary URL fetch

**Risk:** the server fetches internal metadata endpoints or local files.

**Control:** URL parsing accepts only `http(s)://github.com/{owner}/{repo}`. The archive host is
hardcoded to `codeload.github.com`. Local path scanning is only exposed by the CLI and the optional
self-scan endpoint, not by a user-supplied server path.

### GitHub write abuse

**Risk:** a scan report is used to spam issues or modify repositories.

**Controls:**

- writes are off unless `GITHUB_TOKEN` and `RD_GITHUB_WRITE=true`;
- the API requires `confirm=true`;
- the UI requires an explicit checkbox;
- only issue creation is implemented; commits, comments and PR creation are not;
- pull requests remain drafts with patches;
- labels and payloads are generated from report content, not user HTML.

### Prompt injection in repository content

**Risk:** source comments try to instruct an AI provider.

**Controls:** AI receives redacted issue summaries and evidence snippets, not whole files. The
system prompt requires JSON output and disallows invented files. Patches are never applied
automatically. Consent is explicit. Operators should treat AI output as untrusted review material.

### Denial of service

**Controls:** upload/download/uncompressed/file-count limits, per-file caps, scan timeout budget,
concurrent-scan semaphore, per-client rate limit, bounded network timeouts, capped package queries.

For internet-facing deployments also add a reverse-proxy body limit, TLS, request timeouts and
process-level isolation.

## Data retention

Reports are stored for `RD_SCAN_TTL_DAYS` (default 30). Expired rows are removed on startup and by
the `repo-doctor cleanup` command. Deleting `data/repo_doctor.db` removes all stored reports.

Do not store private repository archives. The app only accepts public GitHub URLs and user uploads;
uploads are deleted after analysis and never persisted as archives.

## Reporting a vulnerability

Follow [SECURITY.md](../SECURITY.md). Do not open a public issue containing a live credential.
