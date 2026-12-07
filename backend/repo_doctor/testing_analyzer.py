"""Test-suite presence, framework detection and coverage/CI signals."""

from __future__ import annotations

import json
import re
from typing import Any

from .models import Issue
from .repository_scanner import Snapshot
from .utils import make_issue


def _frameworks(snapshot: Snapshot) -> list[str]:
    found: list[str] = []
    texts = ""
    for name in ("requirements.txt", "pyproject.toml", "package.json", "Pipfile"):
        if snapshot.exists(name):
            texts += snapshot.read(name).lower() + "\n"
    mapping = {
        "pytest": "pytest", "unittest": "unittest", "jest": "Jest", "vitest": "Vitest",
        "mocha": "Mocha", "playwright": "Playwright", "cypress": "Cypress",
        "go test": "go test", "junit": "JUnit", "rspec": "RSpec",
    }
    for token, label in mapping.items():
        if token in texts and label not in found:
            found.append(label)
    if snapshot.exists("go.mod"):
        found.append("go test")
    return found


def _coverage_config(snapshot: Snapshot) -> bool:
    names = {info.path.lower() for info in snapshot.files}
    if any(name in {".coveragerc", "codecov.yml", ".codecov.yml", ".nycrc",
                    ".nycrc.json", "jest.config.js", "jest.config.ts"}
           for name in names):
        return True
    if snapshot.exists("pyproject.toml") and re.search(
        r"\[tool\.coverage|coverage", snapshot.read("pyproject.toml"), re.I
    ):
        return True
    if snapshot.exists("package.json") and re.search(
        r"collectCoverage|coverage", snapshot.read("package.json")
    ):
        return True
    return False


def _ci_tests(snapshot: Snapshot) -> bool:
    for info in snapshot.files:
        if not re.search(r"(^|/)\.github/workflows/.*\.ya?ml$", info.path, re.I) and info.path not in {
            ".gitlab-ci.yml", "Jenkinsfile", ".circleci/config.yml", "azure-pipelines.yml"
        }:
            continue
        if re.search(r"pytest|npm (?:run )?test|pnpm (?:run )?test|yarn test|jest|vitest|"
                     r"go test|cargo test|mvn test|gradle test|unittest",
                     snapshot.read(info), re.I):
            return True
    return False


def _tested_stems(snapshot: Snapshot) -> set[str]:
    stems: set[str] = set()
    for info in snapshot.files:
        if not info.is_test:
            continue
        stem = info.path.rsplit("/", 1)[-1].split(".")[0].lower()
        stem = re.sub(r"^test_|_test$|^test$|\.test$|\.spec$", "", stem)
        stems.add(stem)
        stems.update(part.lower() for part in info.path.split("/") if part)
    return stems


def analyze_testing(snapshot: Snapshot) -> dict[str, Any]:
    test_files = [info for info in snapshot.files if info.is_test]
    frameworks = _frameworks(snapshot)
    coverage = _coverage_config(snapshot)
    ci_tests = _ci_tests(snapshot)
    ratio = len(test_files) / max(1, snapshot.source_files)

    if not snapshot.source_files:
        score = 50
    elif not test_files:
        score = 4
    else:
        score = min(90, 20 + int(ratio * 280))
        if frameworks:
            score += 4
        if coverage:
            score += 4
        if ci_tests:
            score += 4
        score = min(100, score)

    issues: list[Issue] = []
    if snapshot.source_files and not test_files:
        issues.append(make_issue(
            category="testing", severity="high", title="No automated tests detected",
            description="No test files were found. Regressions are likely to reach users unnoticed.",
            remediation="Add a small test suite for the core behaviour, then run it in CI.",
            confidence="confirmed", tags=["no-tests"],
        ))
    elif test_files and ratio < 0.1:
        issues.append(make_issue(
            category="testing", severity="medium", title="Very low test-file ratio",
            description=f"{len(test_files)} test files for {snapshot.source_files} source files.",
            remediation="Cover critical paths first; aim for one meaningful test file per core module.",
            evidence=f"ratio {ratio:.2f}",
            confidence="potential", tags=["test-ratio"],
        ))
    if test_files and not coverage:
        issues.append(make_issue(
            category="testing", severity="low", title="No coverage configuration",
            description="Coverage is not configured, so it is unclear which paths are exercised.",
            remediation="Enable coverage for the test runner and publish the report in CI.",
            confidence="potential", tags=["coverage"],
        ))
    if test_files and not ci_tests:
        issues.append(make_issue(
            category="testing", severity="medium", title="Tests are not run in CI",
            description="Test files exist, but no CI workflow appears to execute them.",
            remediation="Add a test job to the CI workflow and require it before merge.",
            confidence="potential", tags=["ci-tests"],
        ))
    if test_files and not frameworks:
        issues.append(make_issue(
            category="testing", severity="low", title="No test framework declared",
            description="Test files exist but no common runner was detected in the manifests.",
            remediation="Declare the runner (pytest, vitest, jest, go test) so contributors can run it.",
            confidence="potential", tags=["test-framework"],
        ))

    tested = _tested_stems(snapshot)
    missing = []
    candidates = sorted(
        [info for info in snapshot.sources() if info.lines >= 80
         and not info.path.endswith("__init__.py")],
        key=lambda info: info.lines, reverse=True,
    )
    for info in candidates:
        stem = info.path.rsplit("/", 1)[-1].rsplit(".", 1)[0].lower()
        if stem and stem not in tested:
            missing.append((info, stem))
        if len(missing) >= 4:
            break
    for info, stem in missing:
        issues.append(make_issue(
            category="testing", severity="low",
            title=f"No direct test file for {stem}",
            description="This sizable module has no matching test file name. Coverage may come "
                        "from another test, so verify before treating it as untested.",
            remediation=f"Add tests that import `{stem}` and exercise its main paths.",
            file=info.path, evidence=f"{info.lines} lines",
            confidence="potential", tags=["missing-tests"],
            meta={"module": stem},
        ))

    return {
        "score": max(0, score),
        "issues": issues,
        "test_files": len(test_files),
        "source_files": snapshot.source_files,
        "ratio": round(ratio, 3),
        "frameworks": frameworks,
        "coverage_config": coverage,
        "ci_runs_tests": ci_tests,
        "summary": (
            f"{len(test_files)} test files for {snapshot.source_files} source files"
            + (f"; {', '.join(frameworks)}" if frameworks else "")
            if snapshot.source_files else "No source files to test."
        ),
    }
