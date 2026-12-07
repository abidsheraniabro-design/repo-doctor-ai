# Security policy

## Supported versions

| Version | Supported |
|---|---|
| 1.x | Yes |

## Reporting a vulnerability

Please do **not** open a public issue for a security vulnerability or a leaked credential.

Use GitHub's private vulnerability reporting for this repository when available, or contact the
maintainer through the GitHub profile. Include:

- affected version or commit
- a clear description of the issue
- reproduction steps or a minimal proof of concept
- impact assessment
- any suggested fix

Do not include live credentials, private repository contents or other people's data. If a credential
was exposed, revoke and rotate it first.

We aim to acknowledge reports within 7 days and provide a remediation plan for confirmed issues.
Please allow reasonable time for a fix before public disclosure.

## Scope

In scope:

- archive extraction vulnerabilities
- path traversal or workspace escape
- code execution by the scanner
- secret leakage in reports, logs, badges or AI prompts
- authentication or authorization bypass in GitHub write endpoints
- SSRF or unsafe outbound fetch
- denial-of-service issues that bypass existing limits

Out of scope:

- false positives or false negatives in static analysis
- vulnerabilities in a scanned third-party repository
- issues requiring a compromised server environment
- missing security headers with no demonstrated impact
- social engineering

## Safe harbor

Good-faith research that follows this policy and avoids privacy violations, data destruction or
service disruption is welcome. We will not pursue legal action for accidental, non-malicious
findings reported responsibly.
