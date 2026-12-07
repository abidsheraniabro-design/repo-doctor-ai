# Scoring model

Scores are computed from analyzer output. Nothing is seeded from a sample repository.

## Weights

| Key | Label | Weight | Main inputs |
|---|---|---:|---|
| `security` | Security | 24% | critical/high/medium/low findings, Bandit |
| `quality` | Code Quality | 18% | lint and API-usage findings, parse errors |
| `documentation` | Documentation | 14% | README sections, license, examples |
| `testing` | Testing | 14% | test ratio, framework, coverage, CI tests |
| `dependencies` | Dependencies | 10% | OSV advisories, outdated and unused packages |
| `structure` | Project Structure | 8% | README, license, manifest, lockfile, tests, CI, dotfiles |
| `cicd` | CI/CD | 7% | workflow presence and steps, Dependabot, Dockerfile |
| `maintainability` | Maintainability | 5% | complexity, long functions/files, duplication, unused imports |

The overall score is:

```text
overall = round(Σ(category_score × weight) / 100)
```

Grades:

| Score | Grade | Meaning |
|---:|---|---|
| 90–100 | A | Excellent repository health |
| 80–89 | B | Healthy with minor issues |
| 70–79 | C | Needs attention in a few areas |
| 60–69 | D | At risk — fix high-severity findings |
| 0–59 | F | Critical — address security and testing gaps first |

## How category scores are produced

### Security

Starts at 100 and subtracts:

- critical finding: 32
- high finding: 18
- medium finding: 7
- low finding: 2

The score floors at 0. Credential-pattern matches are marked critical (Google API keys are high);
generic assignments are high but marked potential. Dangerous code patterns are potential until a
human confirms them.

### Code quality

Starts at 100 and subtracts 4 per quality finding, capped at a 60-point penalty. Findings include
unused imports, mutable defaults, too many parameters, parse errors and debug statements. Ruff,
when installed, contributes E722/F841 findings.

### Maintainability

Starts at 100 and subtracts four density-based penalties. Each signal is measured against the
repository's own size, so a large project is not punished for a handful of issues:

| Signal | Full penalty | Tolerance |
|---|---:|---|
| Functions above the complexity threshold | 40 | 25% of functions |
| Long functions | 25 | 15% of functions |
| Duplicated lines | 20 | 10% of source lines |
| Oversized files | 15 | 10% of source files |

```text
penalty = 40 × min(1, complex_functions / functions / 0.25)
        + 25 × min(1, long_functions / functions / 0.15)
        + 20 × min(1, duplicated_lines / source_lines / 0.10)
        + 15 × min(1, oversized_files / source_files / 0.10)
maintainability = max(0, round(100 − penalty))
```

Average complexity is reported alongside the score for context, but the score uses only the
fraction of functions that cross the threshold.

### Documentation

Weights from README checks:

| Section | Weight |
|---|---:|
| Description | 20 |
| Installation | 20 |
| Usage | 20 |
| License | 15 |
| Examples | 10 |
| Screenshot/preview | 5 |
| Contributing | 5 |
| Badges | 5 |

A repository with no README is capped at 15 even if a LICENSE file exists.

### Testing

- No source files: neutral 50.
- Source files but no tests: 4.
- Otherwise: `20 + ratio × 280`, capped at 90.
- `+4` when a framework is detected, `+4` for coverage config, `+4` when CI runs tests.
- Overall capped at 100.

The ratio is test files divided by source files, not line coverage. It can be imperfect but is
measured from the repository.

### Dependencies

Starts at 100 and subtracts:

- OSV critical: 26, high: 18, medium: 9, low: 4 (capped at 80 penalty)
- outdated medium: 5, low: 2
- possibly unused package: 2

If no manifest is found but source files exist, score is 85 to avoid treating “not applicable” as
failure. Offline scans inventory manifests but skip advisory and registry checks.

### Structure

Points for detected files:

| Check | Points |
|---|---:|
| README | 24 |
| License | 14 |
| Manifest | 16 |
| Tests | 14 |
| CI | 10 |
| `.gitignore` | 8 |
| Docs directory | 4 |
| Contributing guide | 5 |
| Lockfile | 5 |

### CI/CD

A workflow gives 42 base points, then:

- tests +20
- lint/type check +10
- build +10
- security scan +10
- cache +5
- matrix +3
- Dependabot +5

## Partial reports

If an analyzer fails, its category uses a neutral 50 and the report includes an info finding plus
`analysis_flags.errors`. The report is also visible as “Partial report” in the dashboard. This is
intentional: a partial report is still useful, but it must not look complete.

## What the score is not

- It is not a certification.
- It does not replace a penetration test or manual review.
- It does not measure runtime performance, accessibility or product quality.
- It does not verify whether secrets are live. Rotate first if a real credential was committed.
