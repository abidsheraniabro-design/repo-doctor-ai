# Contributing

Thanks for helping improve Repo Doctor AI.

## Before you start

- Search existing issues and pull requests.
- For a large feature or refactor, open an issue first.
- Never paste live credentials, private repository contents or full provider responses into an issue.

## Development setup

See [docs/development.md](docs/development.md). The short version:

```bash
cd backend && pip install -r requirements.txt && python3 -m pytest -q
cd ../frontend && pnpm install && pnpm typecheck && pnpm build
```

## Pull requests

1. Keep the change focused and explain why it is needed.
2. Add or update tests.
3. Run backend tests and frontend typecheck/build.
4. Update documentation when behavior, configuration or scoring changes.
5. Describe how you verified the change. Include a sample finding when relevant.
6. Do not commit `.env`, database files, build output, archives or real secrets.

## Analyzer changes

- Do not execute repository code or install scripts.
- Bound new file and network operations.
- Mark uncertain results as `potential`, not `confirmed`.
- Preserve evidence redaction.
- Keep issue IDs stable enough for fixes and deduplication.
- Add a fixture that demonstrates a true positive and, where relevant, a false-positive guard.

## Frontend changes

- Preserve strict TypeScript and keyboard accessibility.
- Use existing colors, spacing and cards unless a design change is justified.
- Do not display a score that did not come from the API.
- Ensure loading, empty, partial and error states remain visible.

## Security

Report vulnerabilities privately via [SECURITY.md](SECURITY.md). Do not open a public issue with a
live secret or exploit details.

## License

By contributing, you agree that your contribution is licensed under the MIT License.
