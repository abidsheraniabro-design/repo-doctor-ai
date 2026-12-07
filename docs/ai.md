# AI providers and consent

Static analysis and rule-based fixes are the default. AI is an optional enhancement.

## Supported providers

| Provider | `RD_AI_PROVIDER` | Key | Default model |
|---|---|---|---|
| OpenAI | `openai` | `OPENAI_API_KEY` | `gpt-4o-mini` |
| Google Gemini | `gemini` | `GEMINI_API_KEY` | `gemini-2.5-flash` |
| Anthropic | `anthropic` | `ANTHROPIC_API_KEY` | `claude-3-5-haiku-latest` |
| Ollama | `ollama` | none | `qwen2.5-coder:7b` |

Override with `RD_AI_MODEL`. OpenAI-compatible providers can use `RD_AI_BASE_URL`.

## Consent boundary

A request to `POST /api/scans/{id}/fixes` includes a boolean `consent`:

```json
{ "consent": true }
```

The server only calls a provider when:

1. a provider is configured and available, and
2. `consent` is `true`.

Otherwise it returns deterministic rule-based fixes and a note explaining why. The UI shows an
explicit checkbox when AI is enabled.

## What is sent

Only when consent is granted:

- repository owner/name and a redacted description;
- overall score;
- up to eight findings: title, severity, file, line, redacted description, remediation and a
  redacted snippet capped at 700 characters.

No archive, full file tree, environment variables or unredacted secrets are sent. Prompts are
capped at roughly 18,000 characters.

## What comes back

The provider must return JSON:

```json
{
  "fixes": [
    {
      "issue_id": "security:possible-aws-access-key-committed:app-py:8",
      "title": "Load the key from the environment",
      "explanation": "Rotate the key, remove it from history, and load it at runtime.",
      "patch": "diff --git ...",
      "risk": "high"
    }
  ]
}
```

The response is parsed, clipped and redacted again. Provider errors are shown as a class name only;
keys and raw responses are never logged.

## Fixes are suggestions

- No repository file is modified.
- No patch is applied.
- No commit, branch or pull request is created.
- Review every line, run the tests and rotate any exposed credential first.

## Static fallback

Without AI, rules cover:

- credential findings → `.env.example` and `.gitignore` patches plus rotation guidance;
- unused imports → a removal diff;
- missing README → a project-specific README draft;
- missing tests → a smoke-test skeleton;
- missing `.gitignore` → a safe baseline;
- outdated packages → the exact upgrade command;
- vulnerable packages → advisory link and upgrade guidance;
- Dockerfile problems → non-root and pinned-image guidance.

The API reports `used_ai: false`, `provider: "static"` when the fallback is used.
