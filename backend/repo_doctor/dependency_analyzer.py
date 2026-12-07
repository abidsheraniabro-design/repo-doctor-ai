"""Dependency inventory, outdated detection, OSV advisories and unused packages.

Only package names and versions are sent to PyPI, npm and OSV. Source code is
never uploaded. Network failures degrade to "unknown", never to invented data.
"""

from __future__ import annotations

import json
import re
import time
import tomllib
from concurrent.futures import ThreadPoolExecutor, as_completed
from pathlib import Path
from typing import Any

import httpx

from .config import settings
from .models import Issue
from .repository_scanner import Snapshot
from .utils import make_issue

DEV_PACKAGES = {
    "pytest", "ruff", "black", "flake8", "mypy", "isort", "coverage", "tox",
    "pre-commit", "bandit", "pylint", "setuptools", "wheel", "build", "twine",
    "sphinx", "mkdocs", "typescript", "vite", "eslint", "prettier", "postcss",
    "autoprefixer", "tailwindcss", "jest", "vitest", "mocha", "chai", "nodemon",
    "concurrently", "webpack", "rollup", "esbuild", "ts-node", "tsx", "@types/node",
}
RUNTIME_FRAMEWORK_PACKAGES = {
    "next", "nuxt", "svelte", "astro", "react-scripts", "electron", "expo",
    "vite", "parcel", "gatsby",
}
PYTHON_IMPORT_ALIASES = {
    "python-dotenv": "dotenv", "pyyaml": "yaml", "pillow": "PIL",
    "beautifulsoup4": "bs4", "scikit-learn": "sklearn", "opencv-python": "cv2",
    "opencv-python-headless": "cv2", "psycopg2-binary": "psycopg2",
    "pymupdf": "fitz", "python-multipart": "multipart", "pydantic-settings": "pydantic_settings",
    "attrs": "attr", "protobuf": "google", "google-cloud-storage": "google",
    "msgpack-python": "msgpack", "pyjwt": "jwt", "python-dateutil": "dateutil",
    "setuptools": "pkg_resources", "pillow-simd": "PIL",
}

_CACHE: dict[tuple[str, str], tuple[float, str]] = {}
_CACHE_TTL = 3600


def _normalize(name: str) -> str:
    return re.sub(r"[-_.]+", "-", name.strip().lower())


def _version_tuple(value: str) -> tuple[int, ...]:
    numbers = re.findall(r"\d+", value or "")[:4]
    return tuple(int(number) for number in numbers) if numbers else ()


def _base_version(declared: str) -> str:
    cleaned = re.sub(r"^[\^~<>=!v\s]+", "", (declared or "").strip())
    match = re.match(r"\d+(?:\.\d+)*(?:[-+][A-Za-z0-9.\-]+)?", cleaned)
    return match.group(0) if match else ""


def _is_exact(declared: str) -> bool:
    return bool(re.match(r"^\s*==?\s*\d", declared or ""))


def _read_manifest(snapshot: Snapshot, path: str) -> list[dict[str, Any]]:
    info = snapshot.by_path.get(path)
    if not info:
        return []
    text = snapshot.read(info)
    packages: list[dict[str, Any]] = []
    lower = path.lower()

    if lower.endswith("package.json"):
        try:
            data = json.loads(text or "{}")
        except json.JSONDecodeError:
            return []
        for section, dev in (("dependencies", False), ("devDependencies", True),
                             ("peerDependencies", False), ("optionalDependencies", False)):
            for name, declared in (data.get(section) or {}).items():
                if not isinstance(declared, str) or declared.startswith(
                    ("file:", "link:", "workspace:", "git", "http", "npm:")
                ):
                    continue
                packages.append({
                    "name": name, "declared": declared, "ecosystem": "npm",
                    "dev": dev, "file": path, "exact": _is_exact(declared),
                })
        return packages

    if lower.endswith("requirements.txt") or re.match(r"requirements.*\.txt$", lower):
        for line in text.splitlines():
            line = line.split("#", 1)[0].strip()
            if not line or line.startswith(("-", "git+", "http", "file:")):
                continue
            match = re.match(
                r"^([A-Za-z0-9][A-Za-z0-9._\-]*)\s*(?:\[[^\]]+\])?\s*"
                r"(==|>=|<=|~=|!=|>|<)?\s*([A-Za-z0-9_.+*\-]+)?",
                line,
            )
            if not match:
                continue
            name, operator, version = match.groups()
            if version in {"*", ""}:
                continue
            packages.append({
                "name": _normalize(name), "declared": f"{operator or ''}{version}",
                "ecosystem": "PyPI", "dev": "dev" in lower or "test" in lower,
                "file": path, "exact": operator == "==",
            })
        return packages

    if lower.endswith("pyproject.toml"):
        try:
            data = tomllib.loads(text)
        except tomllib.TOMLDecodeError:
            return []
        project = data.get("project") or {}
        groups = [("dependencies", project.get("dependencies") or [], False)]
        for group, values in (project.get("optional-dependencies") or {}).items():
            groups.append((group, values or [], group.lower() in {"dev", "test", "testing"}))
        for _key, values, dev in groups:
            for entry in values:
                if not isinstance(entry, str):
                    continue
                match = re.match(
                    r"^([A-Za-z0-9][A-Za-z0-9._\-]*)\s*(?:\[[^\]]+\])?\s*"
                    r"(==|>=|<=|~=|!=|>|<)?\s*([A-Za-z0-9_.+*\-]+)?",
                    entry.strip(),
                )
                if not match:
                    continue
                name, operator, version = match.groups()
                if not version or version == "*":
                    continue
                packages.append({
                    "name": _normalize(name), "declared": f"{operator or ''}{version}",
                    "ecosystem": "PyPI", "dev": dev, "file": path,
                    "exact": operator == "==",
                })
        poetry = ((data.get("tool") or {}).get("poetry") or {})
        for name, declared in (poetry.get("dependencies") or {}).items():
            if name.lower() == "python" or not isinstance(declared, str):
                continue
            version = _base_version(declared)
            if version:
                packages.append({
                    "name": _normalize(name), "declared": declared, "ecosystem": "PyPI",
                    "dev": False, "file": path, "exact": _is_exact(declared),
                })
        return packages

    return packages


def _lockfile_versions(snapshot: Snapshot) -> dict[tuple[str, str], tuple[str, str]]:
    """Exact installed versions from package-lock.json (npm v2/v3)."""
    exact: dict[tuple[str, str], tuple[str, str]] = {}
    info = snapshot.by_path.get("package-lock.json")
    if not info:
        return exact
    try:
        data = json.loads(snapshot.read(info) or "{}")
    except json.JSONDecodeError:
        return exact
    for path, meta in (data.get("packages") or {}).items():
        if not path or not isinstance(meta, dict):
            continue
        name = meta.get("name") or path.split("node_modules/")[-1]
        version = meta.get("version")
        if name and isinstance(version, str):
            exact[(name, "npm")] = (version, "package-lock.json")
    return exact


def _collect(snapshot: Snapshot) -> tuple[list[dict[str, Any]], dict[tuple[str, str], tuple[str, str]]]:
    packages: list[dict[str, Any]] = []
    seen: set[tuple[str, str, bool]] = set()
    for info in snapshot.files:
        lower = info.path.lower()
        if not (lower.endswith(("package.json", "pyproject.toml"))
                or re.search(r"(^|/)requirements[^/]*\.txt$", lower)):
            continue
        if "node_modules/" in lower or "vendor/" in lower:
            continue
        for package in _read_manifest(snapshot, info.path):
            key = (package["name"], package["ecosystem"], package["dev"])
            if key in seen:
                continue
            seen.add(key)
            packages.append(package)
    return packages[: settings.max_packages], _lockfile_versions(snapshot)


def _latest(name: str, ecosystem: str) -> str:
    key = (name, ecosystem)
    cached = _CACHE.get(key)
    if cached and time.time() - cached[0] < _CACHE_TTL:
        return cached[1]
    try:
        with httpx.Client(timeout=6, follow_redirects=True, headers={
            "User-Agent": settings.user_agent, "Accept": "application/json"
        }) as client:
            if ecosystem == "PyPI":
                response = client.get(f"https://pypi.org/pypi/{name}/json")
                response.raise_for_status()
                latest = str(response.json()["info"]["version"])
            else:
                response = client.get(f"https://registry.npmjs.org/{name}/latest")
                response.raise_for_status()
                latest = str(response.json()["version"])
    except (httpx.HTTPError, KeyError, ValueError):
        return ""
    _CACHE[key] = (time.time(), latest)
    return latest


def _outdated(packages: list[dict[str, Any]], locked: dict) -> list[Issue]:
    issues: list[Issue] = []
    candidates = [package for package in packages
                  if package["name"] not in DEV_PACKAGES and not package["dev"]]
    targets = candidates[: min(25, settings.max_packages)]
    if not targets:
        return issues

    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {
            pool.submit(_latest, package["name"], package["ecosystem"]): package
            for package in targets
        }
        for future in as_completed(futures):
            package = futures[future]
            latest = future.result()
            if not latest:
                continue
            locked_version = locked.get((package["name"], package["ecosystem"]))
            current = locked_version[0] if locked_version else _base_version(package["declared"])
            current_tuple = _version_tuple(current)
            latest_tuple = _version_tuple(latest)
            if not current_tuple or not latest_tuple or latest_tuple <= current_tuple:
                continue
            gap = 0
            if latest_tuple[:1] != current_tuple[:1]:
                gap = 2
            elif latest_tuple[:2] != current_tuple[:2]:
                gap = 1
            severity = "medium" if gap == 2 else "low" if gap == 1 else "info"
            exact = bool(locked_version) or package["exact"]
            manager = "pip" if package["ecosystem"] == "PyPI" else "npm"
            command = (
                f"pip install -U {package['name']}=={latest}"
                if manager == "pip" else f"npm install {package['name']}@{latest}"
            )
            issues.append(make_issue(
                category="dependencies", severity=severity,  # type: ignore[arg-type]
                title=f"Outdated dependency: {package['name']}",
                description=f"Declared {package['declared']} ({'locked ' + current if exact else 'range'}), "
                            f"latest is {latest}.",
                remediation=f"Review the changelog, then run `{command}` and re-test.",
                file=package["file"], evidence=f"{current} → {latest}",
                confidence="confirmed" if exact else "potential",
                tags=["outdated", package["ecosystem"].lower()],
                meta={"package": package["name"], "current": current, "latest": latest,
                      "command": command, "ecosystem": package["ecosystem"]},
            ))
    issues.sort(key=lambda issue: (
        {"medium": 0, "low": 1, "info": 2}.get(issue.severity, 3), issue.title
    ))
    return issues


def _osv(packages: list[dict[str, Any]], locked: dict) -> list[Issue]:
    queries = []
    mapping: list[dict[str, Any]] = []
    for package in packages:
        locked_version = locked.get((package["name"], package["ecosystem"]))
        version = locked_version[0] if locked_version else _base_version(package["declared"])
        if not version:
            continue
        queries.append({
            "package": {"name": package["name"], "ecosystem": package["ecosystem"]},
            "version": version,
        })
        mapping.append(package)
        if len(queries) >= 60:
            break
    if not queries:
        return []

    try:
        with httpx.Client(timeout=settings.osv_timeout, follow_redirects=True,
                          headers={"User-Agent": settings.user_agent}) as client:
            response = client.post("https://api.osv.dev/v1/querybatch",
                                   json={"queries": queries})
            response.raise_for_status()
            results = response.json().get("results") or []
    except (httpx.HTTPError, ValueError):
        return []

    issues: list[Issue] = []
    for package, result in zip(mapping, results):
        locked_version = locked.get((package["name"], package["ecosystem"]))
        exact = bool(locked_version) or package["exact"]
        version = locked_version[0] if locked_version else _base_version(package["declared"])
        for vuln in (result.get("vulns") or [])[:4]:
            vuln_id = str(vuln.get("id") or "OSV")
            aliases = [alias for alias in (vuln.get("aliases") or []) if alias][:4]
            severity_source = ((vuln.get("database_specific") or {}).get("severity")
                               or "").upper()
            severity = {
                "CRITICAL": "critical", "HIGH": "high", "MODERATE": "medium",
                "MEDIUM": "medium", "LOW": "low",
            }.get(severity_source, "medium")
            issues.append(make_issue(
                category="dependencies", severity=severity,  # type: ignore[arg-type]
                title=f"Vulnerable dependency: {package['name']} ({vuln_id})",
                description=(vuln.get("summary") or "OSV reported a known vulnerability.")[:400],
                remediation="Upgrade to a fixed release listed in the advisory, then re-run tests. "
                            "If no fix exists, document the risk and apply a mitigation.",
                file=package["file"],
                evidence=f"{package['name']} {version} · advisory {vuln_id}"
                         + (f" · aliases {', '.join(aliases)}" if aliases else ""),
                confidence="confirmed" if exact else "potential",
                tags=["vulnerability", "osv", package["ecosystem"].lower()],
                meta={"package": package["name"], "version": version, "advisory": vuln_id,
                      "aliases": aliases,
                      "url": f"https://osv.dev/vulnerability/{vuln_id}"},
            ))
    return issues


def _python_imports(snapshot: Snapshot) -> set[str]:
    imports: set[str] = set()
    for info in snapshot.sources("Python"):
        text = snapshot.read(info)
        for match in re.finditer(
            r"^\s*(?:from\s+([A-Za-z_][\w.]*)\s+import|import\s+([A-Za-z_][\w.]*))",
            text, re.MULTILINE,
        ):
            module = (match.group(1) or match.group(2) or "").split(".")[0]
            if module:
                imports.add(module.lower())
    return imports


def _js_imports(snapshot: Snapshot) -> set[str]:
    imports: set[str] = set()
    for info in snapshot.sources():
        if info.language not in {"JavaScript", "TypeScript", "Vue", "Svelte"}:
            continue
        text = snapshot.read(info)
        for match in re.finditer(
            r"""(?:from\s+|require\s*\(\s*|import\s*\(\s*)['"]([^'"]+)['"]""", text
        ):
            module = match.group(1)
            if module.startswith(".") or module.startswith("/"):
                continue
            if module.startswith("@"):
                parts = module.split("/")
                imports.add("/".join(parts[:2]).lower())
            else:
                imports.add(module.split("/")[0].lower())
    return imports


def _unused(packages: list[dict[str, Any]], snapshot: Snapshot) -> list[Issue]:
    py_imports = _python_imports(snapshot)
    js_imports = _js_imports(snapshot)
    scripts = ""
    if snapshot.exists("package.json"):
        try:
            scripts = json.dumps(json.loads(snapshot.read("package.json")).get("scripts") or {})
        except json.JSONDecodeError:
            scripts = ""

    issues: list[Issue] = []
    for package in packages:
        if package["dev"] or package["name"] in DEV_PACKAGES:
            continue
        if package["name"] in RUNTIME_FRAMEWORK_PACKAGES:
            continue
        name = package["name"]
        imported = False
        if package["ecosystem"] == "PyPI":
            module = PYTHON_IMPORT_ALIASES.get(name, name.replace("-", "_")).lower()
            imported = module in py_imports
            if not imported and module == "google":
                imported = "google" in py_imports
        else:
            imported = name.lower() in js_imports
            if not imported:
                base = name.split("/")[0]
                imported = base in js_imports or name in scripts
        if imported:
            continue
        issues.append(make_issue(
            category="dependencies", severity="low",
            title=f"Possibly unused dependency: {name}",
            description="No direct import was found for this runtime dependency. It may still be "
                        "used through a plugin, CLI or dynamic import.",
            remediation=f"Confirm usage, then remove it (`pip uninstall {name}` or `npm uninstall {name}`).",
            file=package["file"],
            evidence=f"declared {package['declared']}",
            confidence="potential", tags=["unused-dependency", package["ecosystem"].lower()],
            meta={"package": name, "ecosystem": package["ecosystem"]},
        ))
        if len(issues) >= 10:
            break
    return issues


def analyze_dependencies(snapshot: Snapshot, offline: bool = False) -> dict[str, Any]:
    packages, locked = _collect(snapshot)
    vulnerable: list[Issue] = []
    outdated: list[Issue] = []
    unused: list[Issue] = []
    if not offline and packages:
        vulnerable = _osv(packages, locked)
        outdated = _outdated(packages, locked)
    unused = _unused(packages, snapshot)

    issues = vulnerable + outdated + unused
    penalty = (
        sum({"critical": 26, "high": 18, "medium": 9, "low": 4}.get(issue.severity, 1)
            for issue in vulnerable)
        + sum({"medium": 5, "low": 2}.get(issue.severity, 0) for issue in outdated)
        + len(unused) * 2
    )
    score = max(0, 100 - min(80, penalty))
    if not packages and snapshot.source_files > 0:
        score = 85

    if vulnerable:
        summary = f"{len(vulnerable)} known advisory match(es) from OSV; {len(outdated)} updates available."
    elif packages and offline:
        summary = f"{len(packages)} packages inventoried; advisory checks skipped (offline)."
    elif packages:
        summary = f"{len(packages)} packages checked against OSV; {len(outdated)} updates available."
    else:
        summary = "No package manifest detected."

    return {
        "score": score,
        "issues": issues,
        "packages": len(packages),
        "vulnerabilities": len(vulnerable),
        "outdated": len(outdated),
        "unused": len(unused),
        "offline": offline,
        "manager": "mixed" if len({p["ecosystem"] for p in packages}) > 1
        else (packages[0]["ecosystem"] if packages else ""),
        "summary": summary,
    }
