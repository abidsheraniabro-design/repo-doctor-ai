# GitHub integration

## Default behavior

Drafts are always available for scans started from a public GitHub URL. Drafts do not require a
token and never write to GitHub.

Endpoints:

- `GET /api/scans/{id}/github/issue` → issue title, body, labels, branch suggestion
- `GET /api/scans/{id}/github/pr-draft` → PR body, branch suggestion and patch

The issue draft includes the score, category table, top findings, reproduction note and a
false-positive disclaimer. Secret values are redacted.

## Enabling issue creation

Server configuration:

```bash
GITHUB_TOKEN=github_pat_...
RD_GITHUB_WRITE=true
```

The token needs permission to create issues on the target repository. Repo Doctor never stores the
token in a report or returns it from an endpoint.

Client confirmation:

```bash
curl -X POST http://localhost:8000/api/scans/REPORT_ID/github/issue \
  -H 'Content-Type: application/json' \
  -d '{"confirm": true}'
```

Both layers must agree: write enabled on the server **and** `confirm: true` in the request.

## What is not automated

- commits
- branch creation
- pull request creation
- code review comments
- mass issue creation
- repository settings changes

PR drafts exist so a human can create a branch, apply the patch, run tests and open a pull request
manually.

## Branch analysis

Pass a branch to the scan endpoint:

```json
{
  "url": "https://github.com/owner/repository",
  "branch": "release/2.0"
}
```

The branch name is validated and URL-quoted before building the codeload archive URL.

## Private repositories

The app supports public GitHub URLs by default. A token may raise GitHub API limits, but archive
download and semantic guarantees are designed around public content. Do not upload private code
unless you control the deployment and its data retention.

## Failure modes

| Status | Meaning |
|---|---|
| `400` | Report is not linked to a GitHub repository, or the repository/branch is invalid |
| `403` | Writes disabled, `confirm` missing, token rejected or rate limited |
| `404` | Repository/token access problem |
| `502` | GitHub could not be reached or returned an unexpected status |
