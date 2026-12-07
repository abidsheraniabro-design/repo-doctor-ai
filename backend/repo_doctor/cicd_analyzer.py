"""CI/CD workflow and container hygiene analysis."""

from __future__ import annotations

import re
from typing import Any

from .models import Issue
from .repository_scanner import Snapshot
from .utils import make_issue

WORKFLOW_RE = re.compile(
    r"(^|/)(\.github/workflows/.*\.ya?ml|\.gitlab-ci\.yml|Jenkinsfile|"
    r"\.circleci/config\.yml|azure-pipelines\.yml|bitbucket-pipelines\.yml)$",
    re.I,
)


def _workflows(snapshot: Snapshot) -> list:
    return [info for info in snapshot.files if WORKFLOW_RE.search(info.path)]


def analyze_cicd(snapshot: Snapshot) -> dict[str, Any]:
    workflows = _workflows(snapshot)
    texts = "\n".join(snapshot.read(info) for info in workflows)
    has_ci = bool(workflows)
    has_test = bool(re.search(
        r"pytest|npm (?:run )?test|pnpm (?:run )?test|yarn test|jest|vitest|"
        r"go test|cargo test|mvn test|gradle test|unittest", texts, re.I))
    has_lint = bool(re.search(r"ruff|flake8|eslint|pylint|mypy|black|prettier|golangci", texts, re.I))
    has_build = bool(re.search(r"npm run build|pnpm build|yarn build|docker build|"
                               r"pip wheel|python -m build|cargo build|go build|mvn package",
                               texts, re.I))
    has_security = bool(re.search(r"codeql|trivy|snyk|bandit|semgrep|dependency-review|"
                                  r"osv-scanner|grype", texts, re.I))
    has_cache = bool(re.search(r"cache|setup-node|setup-python", texts, re.I))
    has_matrix = bool(re.search(r"matrix\s*:", texts, re.I))
    has_deploy = bool(re.search(r"deploy|pages|publish|release", texts, re.I))
    dependabot = bool(snapshot.key_files.get("dependabot"))

    dockerfile = next((
        info for info in snapshot.files
        if info.path.rsplit("/", 1)[-1].lower() == "dockerfile"
    ), None)
    docker_text = snapshot.read(dockerfile) if dockerfile else ""
    docker_multi_stage = len(re.findall(r"(?im)^\s*FROM\s+", docker_text)) > 1
    docker_non_root = bool(re.search(r"(?im)^\s*USER\s+(?!root\b)\S+", docker_text))
    base_images = re.findall(r"(?im)^\s*FROM\s+([^\s]+)", docker_text)
    latest_tag = any(
        ":" not in image or image.rsplit(":", 1)[-1].lower() == "latest"
        for image in base_images
    )

    score = 0
    if has_ci:
        score = 42
        score += 20 if has_test else 0
        score += 10 if has_lint else 0
        score += 10 if has_build else 0
        score += 10 if has_security else 0
        score += 5 if has_cache else 0
        score += 3 if has_matrix else 0
    score += 5 if dependabot else 0
    score = min(100, score)

    issues: list[Issue] = []
    if not has_ci:
        issues.append(make_issue(
            category="cicd", severity="high", title="No CI/CD workflow detected",
            description="No GitHub Actions, GitLab CI, CircleCI or equivalent configuration "
                        "was found. Checks depend on each contributor's machine.",
            remediation="Add a CI workflow that installs dependencies and runs tests and lint.",
            tags=["no-ci"], confidence="confirmed",
        ))
    if has_ci and not has_test:
        issues.append(make_issue(
            category="cicd", severity="medium", title="CI does not run tests",
            description="A workflow exists but no common test command was detected.",
            remediation="Add an explicit test step and make it required before merge.",
            file=workflows[0].path, confidence="potential", tags=["ci-tests"],
        ))
    if has_ci and not has_lint:
        issues.append(make_issue(
            category="cicd", severity="low", title="CI has no lint or type-check step",
            description="Style and type regressions are not blocked automatically.",
            remediation="Add ruff/eslint and mypy/tsc to CI.",
            file=workflows[0].path, confidence="potential", tags=["ci-lint"],
        ))
    if has_ci and not has_security:
        issues.append(make_issue(
            category="cicd", severity="medium", title="CI has no security scan",
            description="No CodeQL, dependency review, OSV, Trivy or Bandit step was detected.",
            remediation="Add dependency review and a static security scanner to CI.",
            file=workflows[0].path, confidence="potential", tags=["ci-security"],
        ))
    if not dependabot:
        issues.append(make_issue(
            category="cicd", severity="info", title="Dependabot is not configured",
            description="Dependency updates and advisories are not automated.",
            remediation="Add .github/dependabot.yml for your package ecosystems.",
            file=".github/dependabot.yml", confidence="potential", tags=["dependabot"],
        ))
    if dockerfile:
        if not docker_non_root:
            issues.append(make_issue(
                category="cicd", severity="medium", title="Dockerfile does not switch to a non-root user",
                description="Containers running as root increase the impact of a compromise.",
                remediation="Create a dedicated user and add a USER instruction before the entrypoint.",
                file=dockerfile.path, confidence="potential", tags=["docker", "root-user"],
            ))
        if latest_tag:
            issues.append(make_issue(
                category="cicd", severity="low", title="Docker base image is not pinned",
                description="A floating or :latest base image makes builds non-reproducible.",
                remediation="Pin a specific version or digest in the FROM instruction.",
                file=dockerfile.path, evidence=", ".join(base_images[:3]),
                confidence="potential", tags=["docker", "pinned-image"],
            ))

    return {
        "score": max(0, min(100, score)),
        "issues": issues,
        "providers": [info.path for info in workflows][:5],
        "has_ci": has_ci,
        "runs_tests": has_test,
        "runs_lint": has_lint,
        "runs_build": has_build,
        "runs_security": has_security,
        "caches": has_cache,
        "matrix": has_matrix,
        "deploy": has_deploy,
        "dependabot": dependabot,
        "docker": {
            "present": bool(dockerfile),
            "multi_stage": docker_multi_stage,
            "non_root": docker_non_root,
            "pinned": bool(dockerfile) and not latest_tag,
            "path": dockerfile.path if dockerfile else "",
        },
        "summary": (
            f"{len(workflows)} workflow file(s); "
            + ", ".join(filter(None, [
                "tests" if has_test else "", "lint" if has_lint else "",
                "build" if has_build else "", "security" if has_security else "",
            ])) if has_ci else "No CI configuration detected."
        ),
    }
