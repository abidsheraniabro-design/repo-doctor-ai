## What changed

<!-- Explain the problem and the approach. -->

## Why

<!-- User impact, correctness or security rationale. -->

## Verification

- [ ] `cd backend && python3 -m pytest -q`
- [ ] `cd frontend && pnpm typecheck && pnpm build`
- [ ] manually scanned a real repository or the sample
- [ ] no raw secret, private code or token is included in this PR

## Analyzer checklist (if applicable)

- [ ] no repository code or install script is executed
- [ ] file/network operations are bounded
- [ ] uncertain findings are marked `potential`
- [ ] evidence passes through redaction
- [ ] tests cover a true positive and a false-positive guard

## Screenshots (UI changes)

<!-- Use fabricated data or a local sample. Do not expose private repositories. -->
