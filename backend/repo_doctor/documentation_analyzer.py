"""README quality checks and a generated, project-specific README draft."""

from __future__ import annotations

import json
import re
import tomllib
from typing import Any

from .models import Issue, ReadmeDraft, RepoInfo
from .repository_scanner import Snapshot
from .sanitize import redact_text
from .utils import make_issue

SECTION_PATTERNS = {
    "description": re.compile(r"^#\s+.+\n+(?!#)(.{40,})", re.MULTILINE | re.DOTALL),
    "installation": re.compile(r"(?im)^#{1,4}\s*(installation|install|setup|getting started)\b"),
    "usage": re.compile(r"(?im)^#{1,4}\s*(usage|quick ?start|how to use|example)\b"),
    "license": re.compile(r"(?im)^#{1,4}\s*licen[cs]e\b"),
    "contributing": re.compile(r"(?im)^#{1,4}\s*(contributing|contribution|development)\b"),
    "screenshots": re.compile(r"(?im)(!\[[^\]]*\]\([^)]+\)|<img\s[^>]*src=)"),
    "badges": re.compile(r"(?i)(shields\.io|badge\.fury|badgen\.net|codecov\.io|badge)"),
}


def _find_readme(snapshot: Snapshot) -> tuple[str, str]:
    candidates = [
        info for info in snapshot.files
        if re.fullmatch(r"(readme|readme\.[a-z]+)", info.path.lower())
        or re.search(r"(^|/)readme\.(md|markdown|rst|txt)$", info.path.lower())
    ]
    if not candidates:
        return "", ""
    candidates.sort(key=lambda info: (info.path.count("/"), len(info.path)))
    info = candidates[0]
    return info.path, snapshot.read(info)


def _has_code_block(text: str) -> bool:
    return "```" in text or bool(re.search(r"(?m)^    \S", text))


def _check_sections(text: str, snapshot: Snapshot) -> dict[str, bool]:
    sections = {
        key: bool(pattern.search(text)) for key, pattern in SECTION_PATTERNS.items()
    }
    sections["description"] = bool(sections["description"]) or (
        len(re.sub(r"!\[[^\]]*\]\([^)]*\)", "", text).strip()) > 120
    )
    sections["examples"] = _has_code_block(text)
    sections["license"] = sections["license"] or bool(snapshot.key_files.get("license"))
    image_urls = re.findall(r"!\[[^\]]*\]\(([^)\s]+)", text)
    image_urls += re.findall(r"<img[^>]+src=[\"']([^\"']+)", text, re.I)
    real_images = [
        url for url in image_urls
        if not re.search(r"shields\.io|badge|codecov|travis|circleci|badgen", url, re.I)
    ]
    sections["screenshots"] = bool(real_images) or bool(
        re.search(r"(?i)(screenshot|demo\.gif|preview\.(png|jpg|gif))", text)
    )
    sections["contributing"] = sections["contributing"] or bool(
        snapshot.key_files.get("contributing")
    )
    return sections


def _missing(sections: dict[str, bool]) -> list[tuple[str, str, str, str]]:
    rules = [
        ("description", "medium", "README has no clear project description",
         "Add a short paragraph explaining what the project does and who it is for."),
        ("installation", "high", "README is missing installation instructions",
         "Add exact install commands and supported runtimes/versions."),
        ("usage", "medium", "README is missing usage examples",
         "Show the smallest working command or code sample."),
        ("examples", "low", "README has no code examples",
         "Add a fenced code block that readers can copy."),
        ("screenshots", "low", "README has no screenshots or preview",
         "Add a screenshot, diagram or demo GIF near the top."),
        ("license", "high", "README does not state the license",
         "Add a License section and a LICENSE file so reuse is unambiguous."),
        ("contributing", "low", "README does not explain how to contribute",
         "Link to CONTRIBUTING.md and describe the review/test workflow."),
        ("badges", "info", "README has no status badges",
         "Add CI, license or health badges to signal project status."),
    ]
    return [rule for rule in rules if not sections.get(rule[0])]


def _project_name(snapshot: Snapshot, repo: RepoInfo | None) -> str:
    for name in ("package.json",):
        if snapshot.exists(name):
            try:
                data = json.loads(snapshot.read(name) or "{}")
                if isinstance(data.get("name"), str) and data["name"].strip():
                    return data["name"].strip()
            except json.JSONDecodeError:
                pass
    if snapshot.exists("pyproject.toml"):
        try:
            data = tomllib.loads(snapshot.read("pyproject.toml"))
            name = (data.get("project") or {}).get("name")
            if isinstance(name, str) and name.strip():
                return name.strip()
        except tomllib.TOMLDecodeError:
            pass
    return (repo.name if repo else "") or snapshot.root.name or "project"


def _description(snapshot: Snapshot, repo: RepoInfo | None) -> str:
    if repo and repo.description:
        return redact_text(re.sub(r"[<>]", "", repo.description).strip()[:240])
    if snapshot.exists("package.json"):
        try:
            description = json.loads(snapshot.read("package.json")).get("description")
            if isinstance(description, str) and description.strip():
                return redact_text(re.sub(r"[<>]", "", description).strip()[:240])
        except json.JSONDecodeError:
            pass
    if snapshot.exists("pyproject.toml"):
        try:
            description = (tomllib.loads(snapshot.read("pyproject.toml")).get("project") or {}).get("description")
            if isinstance(description, str) and description.strip():
                return redact_text(re.sub(r"[<>]", "", description).strip()[:240])
        except tomllib.TOMLDecodeError:
            pass
    return "A short description of what this project does and who it is for."


def _install_command(snapshot: Snapshot) -> tuple[str, str]:
    if snapshot.exists("pnpm-lock.yaml"):
        return "pnpm install", "Node.js + pnpm"
    if snapshot.exists("yarn.lock"):
        return "yarn install", "Node.js + Yarn"
    if snapshot.exists("package-lock.json") or snapshot.exists("package.json"):
        return "npm install", "Node.js"
    if snapshot.exists("pyproject.toml") or snapshot.exists("setup.py"):
        return "python3 -m pip install -e .", "Python 3.10+"
    if snapshot.exists("requirements.txt"):
        return "python3 -m pip install -r requirements.txt", "Python 3.10+"
    if snapshot.exists("go.mod"):
        return "go mod download", "Go"
    if snapshot.exists("Cargo.toml"):
        return "cargo build", "Rust"
    if snapshot.exists("composer.json"):
        return "composer install", "PHP + Composer"
    if snapshot.exists("Gemfile"):
        return "bundle install", "Ruby"
    return "# Add your install command here", "See project files"


def _usage_lines(snapshot: Snapshot) -> list[str]:
    lines: list[str] = []
    if snapshot.exists("package.json"):
        try:
            scripts = json.loads(snapshot.read("package.json")).get("scripts") or {}
        except json.JSONDecodeError:
            scripts = {}
        for name in ("dev", "start", "build", "test"):
            if name in scripts:
                lines.append(f"npm run {name}")
    elif snapshot.exists("go.mod"):
        lines.append("go run .")
    elif snapshot.exists("Cargo.toml"):
        lines.append("cargo run")
    if not lines:
        for candidate in ("main.py", "app.py", "manage.py", "index.js", "src/main.ts"):
            if snapshot.exists(candidate):
                lines.append(f"python3 {candidate}" if candidate.endswith(".py")
                             else f"node {candidate}")
                break
    if not lines:
        lines.append("# Describe the smallest working command here")
    return lines


def _top_dirs(snapshot: Snapshot) -> list[str]:
    counts: dict[str, int] = {}
    for info in snapshot.files:
        first = info.path.split("/")[0]
        if "/" in info.path and not first.startswith("."):
            counts[first] = counts.get(first, 0) + 1
    return [name for name, _ in sorted(counts.items(), key=lambda item: item[1], reverse=True)[:8]]


def generate_readme(snapshot: Snapshot, repo: RepoInfo | None = None,
                    health_badge: str = "REPLACE_WITH_HEALTH_BADGE") -> ReadmeDraft:
    readme_path, existing = _find_readme(snapshot)
    sections = _check_sections(existing, snapshot)
    name = _project_name(snapshot, repo)
    description = _description(snapshot, repo)
    install, runtime = _install_command(snapshot)
    usage = _usage_lines(snapshot)
    language = next(iter(snapshot.languages), "your stack")
    frameworks = ", ".join(snapshot.frameworks[:5]) or language
    dirs = _top_dirs(snapshot)
    tests = snapshot.test_files

    tree = "\n".join(f"  {name}/" for name in dirs) or "  src/"
    markdown = f"""# {name}

{health_badge}

{description}

## Features

- <!-- List the three to five things this project does best -->

## Tech stack

- {frameworks}
- {runtime}

## Installation

```sh
git clone {repo.url if repo and repo.url else "https://github.com/OWNER/REPOSITORY.git"}
cd {name}
{install}
```

## Usage

```sh
{chr(10).join(usage)}
```

<!-- Add a screenshot or short demo GIF here. -->

## Project structure

```text
{tree}
```

## Testing

{f"This project includes {tests} test files. Run the project test command." if tests else "No test suite was detected. Add one and document the command here."}

## Contributing

Read [CONTRIBUTING.md](CONTRIBUTING.md) before opening an issue or pull request.
Keep changes focused, add tests, and describe how you verified the change.

## Security

Do not paste real credentials into issues. Report vulnerabilities privately as described
in [SECURITY.md](SECURITY.md).

## License

This project is released under the license in [LICENSE](LICENSE).
"""
    return ReadmeDraft(
        markdown=markdown,
        coverage={key: bool(value) for key, value in sections.items()},
        generated_by="template",
    )


def analyze_documentation(snapshot: Snapshot, repo: RepoInfo | None = None) -> dict[str, Any]:
    path, text = _find_readme(snapshot)
    sections = _check_sections(text, snapshot) if text else {
        key: False for key in SECTION_PATTERNS
    }
    if not text:
        sections["license"] = bool(snapshot.key_files.get("license"))
        sections["contributing"] = bool(snapshot.key_files.get("contributing"))

    weights = {
        "description": 20, "installation": 20, "usage": 20, "examples": 10,
        "screenshots": 5, "license": 15, "contributing": 5, "badges": 5,
    }
    score = sum(weight for key, weight in weights.items() if sections.get(key))
    if not text:
        score = min(score, 15)  # a LICENSE alone cannot make a README healthy

    issues: list[Issue] = []
    if not text:
        issues.append(make_issue(
            category="documentation", severity="high", title="No README found",
            description="A repository without a README is hard to evaluate, install or trust.",
            remediation="Generate a README with Repo Doctor, then add real install and usage commands.",
            tags=["readme"],
        ))
    for key, severity, title, remediation in (_missing(sections) if text else []):
        issues.append(make_issue(
            category="documentation", severity=severity,  # type: ignore[arg-type]
            title=title,
            description="The README check looks for this section and did not find it.",
            remediation=remediation,
            file=path or "README.md",
            evidence=f"section:{key}",
            confidence="confirmed" if text else "potential",
            tags=["readme", key],
            meta={"section": key},
        ))

    draft = generate_readme(snapshot, repo)
    return {
        "score": max(0, min(100, score)),
        "issues": issues,
        "sections": sections,
        "readme_path": path,
        "readme_length": len(text),
        "headings": len(re.findall(r"(?m)^#{1,6}\s", text)),
        "code_blocks": text.count("```") // 2,
        "readme_draft": draft,
        "summary": (
            "README covers the essentials." if score >= 80
            else "README is missing sections that help new users get started."
            if text else "No README file detected."
        ),
    }
