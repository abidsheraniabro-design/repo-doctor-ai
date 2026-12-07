# Deployment

## Single-container deployment

```bash
docker compose up --build -d
```

The image builds the React dashboard, installs the Python backend and serves both on port 8000.
SQLite and temporary workspaces live under `/app/data`; the compose file mounts `./data` there.

Set `RD_PUBLIC_BASE_URL` to the public HTTPS origin. Without it, share links and badge URLs use the
request origin.

## Reverse proxy checklist

- terminate TLS
- cap request body size slightly above `RD_MAX_UPLOAD_BYTES`
- set generous read timeouts for scans (60–180 seconds)
- forward only necessary headers
- restrict access to `/api/docs` if the deployment is public
- add authentication if private uploads are allowed
- do not expose the SQLite volume publicly

Example Caddy block:

```caddy
doctor.example.com {
    encode zstd gzip
    request_body {
        max_size 60MB
    }
    reverse_proxy 127.0.0.1:8000 {
        transport http {
            read_timeout 180s
        }
    }
}
```

## Production environment

```bash
RD_PUBLIC_BASE_URL=https://doctor.example.com
RD_CORS_ORIGINS=https://doctor.example.com
RD_DB_PATH=/var/lib/repo-doctor/repo_doctor.db
RD_TEMP_ROOT=/var/lib/repo-doctor/workspaces
RD_MAX_CONCURRENT_SCANS=2
RD_OFFLINE=false
```

Keep the data directory mode `0700` owned by the service user. Reports may contain file names and
code snippets, even though secrets are redacted.

## Scaling

The default design is a single process:

- SQLite report storage
- in-process rate limiting
- local temporary workspaces

To scale horizontally:

1. move reports to PostgreSQL (schema fields map directly);
2. move rate limiting to Redis;
3. use shared or node-local temp storage with cleanup;
4. use a job queue for long scans;
5. ensure only one worker claims cleanup.

Until then, run one container behind the proxy. Multiple Uvicorn workers are possible, but each has
its own SQLite writer and rate limiter; keep `--workers 1` unless you understand those trade-offs.

## Health checks

`GET /api/health` returns `{"status":"ok"}`. The Docker image checks it every 30 seconds.

## Backups

Back up `repo_doctor.db` if share links matter. Reports are TTL-bound and not source archives.
Uploads are never persisted.

## Offline / air-gapped mode

```bash
RD_OFFLINE=true
```

Disables OSV, PyPI and npm lookups. Dependency inventory and unused-package checks still run. The
dashboard shows an “Offline mode” badge.

## GitHub and AI

Only configure credentials if you need those features:

```bash
GITHUB_TOKEN=...
RD_GITHUB_WRITE=true

RD_AI_PROVIDER=anthropic
ANTHROPIC_API_KEY=...
```

Never expose these in frontend build variables. They are read server-side only.

## Observability

The API returns `X-Response-Time` and `X-RateLimit-Remaining`. Add a reverse-proxy access log and
application-level logging if needed. Do not log request bodies for uploads or provider keys.
