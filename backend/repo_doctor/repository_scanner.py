"""Detect languages, frameworks, structure and key project files."""

from __future__ import annotations

import json
import re
import tomllib
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from .models import Issue
from .utils import (LANGUAGE_BY_EXT, SOURCE_EXTENSIONS, TEXT_EXTENSIONS,
                    count_lines, iter_files, make_issue, read_text, relative)


@dataclass
class FileInfo:
    path: str
    abs_path: Path
    ext: str
    size: int
    lines: int
    language: str
    is_source: bool
    is_test: bool
    is_config: bool
    is_doc: bool


@dataclass
class Snapshot:
    root: Path
    files: list[FileInfo] = field(default_factory=list)
    by_path: dict[str, FileInfo] = field(default_factory=dict)
    languages: dict[str, int] = field(default_factory=dict)
    frameworks: list[str] = field(default_factory=list)
    key_files: dict[str, bool] = field(default_factory=dict)
    total_lines: int = 0
    source_files: int = 0
    test_files: int = 0
    _text: dict[str, str] = field(default_factory=dict, repr=False)

    def read(self, item: str | FileInfo | Path) -> str:
        if isinstance(item, FileInfo):
            key = item.path
        elif isinstance(item, Path):
            key = relative(self.root, item)
        else:
            key = item
        if key not in self._text:
            info = self.by_path.get(key)
            path = info.abs_path if info else self.root / key
            self._text[key] = read_text(path)
        return self._text[key]

    def exists(self, *names: str) -> bool:
        lowered = {path.lower() for path in self.by_path}
        return any(name.lower() in lowered for name in names)

    def find(self, pattern: str) -> list[FileInfo]:
        compiled = re.compile(pattern, re.I)
        return [info for info in self.files if compiled.search(info.path)]

    def sources(self, language: str | None = None) -> list[FileInfo]:
        return [
            info for info in self.files
            if info.is_source and (language is None or info.language == language)
        ]


def _is_test_path(path: str) -> bool:
    lowered = path.lower()
    parts = lowered.split("/")
    return (
        any(part in {"test", "tests", "__tests__", "spec", "specs", "testing"} for part in parts[:-1])
        or lowered.startswith(("test_", "tests/"))
        or "/test_" in lowered
        or "/tests/" in lowered
        or bool(re.search(r"(_test|\.test|\.spec|_spec)\.[a-z0-9]+$", lowered))
    )


def _detect_frameworks(snapshot: Snapshot) -> list[str]:
    found: list[str] = []

    def add(name: str) -> None:
        if name and name not in found:
            found.append(name)

    package_path = snapshot.by_path.get("package.json")
    if package_path:
        try:
            package = json.loads(snapshot.read(package_path) or "{}")
        except json.JSONDecodeError:
            package = {}
        deps = {**package.get("dependencies", {}), **package.get("devDependencies", {})}
        mapping = {
            "next": "Next.js", "react": "React", "vue": "Vue", "svelte": "Svelte",
            "astro": "Astro", "@angular/core": "Angular", "express": "Express",
            "fastify": "Fastify", "@nestjs/core": "NestJS", "electron": "Electron",
            "tailwindcss": "Tailwind CSS", "vite": "Vite", "jest": "Jest",
            "vitest": "Vitest", "typescript": "TypeScript", "prisma": "Prisma",
        }
        for package_name, label in mapping.items():
            if package_name in deps:
                add(label)

    python_text = ""
    for name in ("requirements.txt", "pyproject.toml", "Pipfile", "setup.py", "setup.cfg"):
        info = snapshot.by_path.get(name)
        if info:
            python_text += snapshot.read(info).lower() + "\n"
    python_mapping = {
        "fastapi": "FastAPI", "django": "Django", "flask": "Flask",
        "streamlit": "Streamlit", "pytest": "pytest", "sqlalchemy": "SQLAlchemy",
        "pydantic": "Pydantic", "torch": "PyTorch", "tensorflow": "TensorFlow",
        "pandas": "pandas", "langchain": "LangChain",
    }
    for package_name, label in python_mapping.items():
        if re.search(rf"\b{re.escape(package_name)}\b", python_text):
            add(label)
    if snapshot.exists("manage.py"):
        add("Django")
    if snapshot.exists("next.config.js", "next.config.ts", "next.config.mjs"):
        add("Next.js")
    if snapshot.exists("angular.json"):
        add("Angular")
    if snapshot.exists("vite.config.js", "vite.config.ts"):
        add("Vite")

    go_text = snapshot.read("go.mod") if snapshot.exists("go.mod") else ""
    for token, label in (("gin-gonic/gin", "Gin"), ("labstack/echo", "Echo"),
                         ("gofiber/fiber", "Fiber")):
        if token in go_text:
            add(label)
    cargo_text = snapshot.read("Cargo.toml") if snapshot.exists("Cargo.toml") else ""
    for token, label in (("actix-web", "Actix"), ("axum", "Axum"), ("tokio", "Tokio")):
        if token in cargo_text:
            add(label)
    if snapshot.exists("Dockerfile", "docker-compose.yml", "compose.yaml"):
        add("Docker")
    return found


def _key_files(snapshot: Snapshot) -> dict[str, bool]:
    paths = {path.lower() for path in snapshot.by_path}
    basenames = {Path(path).name.lower() for path in paths}
    return {
        "readme": any(name.startswith("readme") for name in basenames),
        "license": any(name.startswith("license") or name.startswith("copying")
                       for name in basenames),
        "gitignore": ".gitignore" in basenames,
        "manifest": bool(
            {"package.json", "pyproject.toml", "requirements.txt", "go.mod",
             "cargo.toml", "pom.xml", "build.gradle", "composer.json", "gemfile"}
            & basenames
        ),
        "lockfile": bool(
            {"package-lock.json", "pnpm-lock.yaml", "yarn.lock", "poetry.lock",
             "pipfile.lock", "go.sum", "cargo.lock", "uv.lock"}
            & basenames
        ),
        "tests": any(
            _is_test_path(path) for path in paths
        ) or bool({"tests", "test", "__tests__", "spec"} & {p.split("/")[0] for p in paths}),
        "ci": any(path.startswith(".github/workflows/") and path.endswith((".yml", ".yaml"))
                  for path in paths),
        "docker": bool({"dockerfile", "docker-compose.yml", "compose.yaml"} & basenames),
        "contributing": any(name.startswith("contributing") for name in basenames),
        "code_of_conduct": any("code_of_conduct" in name for name in basenames),
        "security_policy": "security.md" in basenames,
        "changelog": any(name.startswith("changelog") for name in basenames),
        "env_example": any(name in {".env.example", ".env.sample", "env.example"}
                           for name in basenames),
        "editorconfig": ".editorconfig" in basenames,
        "dependabot": any("dependabot" in path for path in paths),
        "dockerignore": ".dockerignore" in basenames,
        "docs": any(path.startswith(("docs/", "doc/")) for path in paths),
    }


def _project_description(snapshot: Snapshot) -> str:
    if snapshot.exists("package.json"):
        try:
            data = json.loads(snapshot.read("package.json") or "{}")
            if isinstance(data.get("description"), str):
                return data["description"]
        except json.JSONDecodeError:
            pass
    if snapshot.exists("pyproject.toml"):
        try:
            data = tomllib.loads(snapshot.read("pyproject.toml"))
            description = data.get("project", {}).get("description")
            if isinstance(description, str):
                return description
        except tomllib.TOMLDecodeError:
            pass
    return ""


def build_snapshot(root: Path, exclude: set[str] | None = None) -> Snapshot:
    snapshot = Snapshot(root=root)
    for path in iter_files(root, exclude=exclude):
        suffix = path.suffix.lower()
        if suffix and suffix not in TEXT_EXTENSIONS and path.name not in {
            "Dockerfile", "Makefile", "LICENSE", "README", ".gitignore",
            ".dockerignore", ".env.example",
        }:
            # Keep a lightweight entry for images/docs so presence checks work.
            info = FileInfo(
                path=relative(root, path), abs_path=path, ext=suffix,
                size=path.stat().st_size, lines=0, language="Other",
                is_source=False, is_test=False, is_config=False,
                is_doc=suffix in {".png", ".jpg", ".jpeg", ".gif", ".svg", ".webp"},
            )
            snapshot.files.append(info)
            snapshot.by_path[info.path] = info
            continue
        text = read_text(path)
        lines = count_lines(text)
        language = LANGUAGE_BY_EXT.get(suffix, "Other")
        info = FileInfo(
            path=relative(root, path),
            abs_path=path,
            ext=suffix,
            size=path.stat().st_size,
            lines=lines,
            language=language,
            is_source=suffix in SOURCE_EXTENSIONS,
            is_test=_is_test_path(relative(root, path)),
            is_config=suffix in {".json", ".yaml", ".yml", ".toml", ".ini", ".cfg"}
            or path.name.lower() in {"dockerfile", "makefile"},
            is_doc=suffix in {".md", ".markdown", ".rst", ".txt", ".adoc"}
            or path.name.lower().startswith(("readme", "license", "changelog")),
        )
        snapshot.files.append(info)
        snapshot.by_path[info.path] = info
        snapshot.total_lines += lines
        if info.is_source:
            snapshot.source_files += 1
            snapshot.languages[language] = snapshot.languages.get(language, 0) + max(lines, 1)
        if info.is_test:
            snapshot.test_files += 1
    snapshot.languages = dict(sorted(snapshot.languages.items(), key=lambda item: item[1],
                                     reverse=True))
    snapshot.key_files = _key_files(snapshot)
    snapshot.frameworks = _detect_frameworks(snapshot)
    return snapshot


def analyze_structure(snapshot: Snapshot) -> dict[str, Any]:
    checks = [
        ("readme", 24, "README"),
        ("license", 14, "LICENSE"),
        ("manifest", 16, "dependency manifest"),
        ("tests", 14, "test suite"),
        ("ci", 10, "CI workflow"),
        ("gitignore", 8, ".gitignore"),
        ("docs", 4, "docs folder"),
        ("contributing", 5, "CONTRIBUTING guide"),
        ("lockfile", 5, "lockfile"),
    ]
    score = sum(points for key, points, _ in checks if snapshot.key_files.get(key))
    issues: list[Issue] = []

    if not snapshot.key_files.get("gitignore"):
        issues.append(make_issue(
            category="structure", severity="medium", title="No .gitignore file",
            description="Build output, caches, virtual environments and local secrets can be "
                        "committed accidentally.",
            remediation="Add a .gitignore for your language and commit it before adding secrets.",
            file=".gitignore", tags=["hygiene"],
        ))
    if not snapshot.key_files.get("manifest"):
        issues.append(make_issue(
            category="structure", severity="medium", title="No dependency manifest detected",
            description="No package.json, pyproject.toml, requirements.txt, go.mod or equivalent "
                        "was found, so builds are not reproducible.",
            remediation="Add a manifest that pins your runtime dependencies.",
            tags=["reproducibility"], confidence="potential",
        ))
    if not snapshot.key_files.get("lockfile") and snapshot.key_files.get("manifest"):
        issues.append(make_issue(
            category="structure", severity="low", title="No dependency lockfile",
            description="Dependencies are declared but not locked, so installs can drift between "
                        "machines and CI.",
            remediation="Commit the lockfile generated by your package manager (e.g. pnpm-lock.yaml).",
            tags=["reproducibility"], confidence="potential",
        ))
    if snapshot.source_files == 0:
        issues.append(make_issue(
            category="structure", severity="high", title="No source code found",
            description="The repository has documentation or assets but no recognized source files.",
            remediation="Check the repository contents and language extensions.",
            tags=["empty-repository"], confidence="potential",
        ))

    return {
        "score": max(0, min(100, score)),
        "issues": issues,
        "checks": {key: bool(snapshot.key_files.get(key)) for key, _, _ in checks},
        "languages": snapshot.languages,
        "frameworks": snapshot.frameworks,
        "key_files": snapshot.key_files,
        "total_lines": snapshot.total_lines,
        "source_files": snapshot.source_files,
        "test_files": snapshot.test_files,
        "files": len(snapshot.files),
        "project_description": _project_description(snapshot),
    }
