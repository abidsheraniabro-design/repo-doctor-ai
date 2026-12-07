"""Code quality and maintainability analysis using Python AST and parser-free
checks for JavaScript/TypeScript. Nothing from the repository is executed."""

from __future__ import annotations

import ast
import json
import re
import shutil
import subprocess
from collections import defaultdict
from pathlib import Path
from typing import Any

from .models import Issue
from .repository_scanner import FileInfo, Snapshot
from .utils import make_issue

MAX_COMPLEXITY = 10
MAX_FUNCTION_LINES = 70
MAX_FILE_LINES = 700
DUPLICATE_WINDOW = 8
MAX_DUPLICATES = 5


class _Complexity(ast.NodeVisitor):
    def __init__(self, root: ast.AST):
        self.root = root
        self.score = 1

    def generic_visit(self, node):
        if node is not self.root and isinstance(
            node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef)
        ):
            return
        super().generic_visit(node)

    def visit_If(self, node):
        self.score += 1
        self.generic_visit(node)

    def visit_For(self, node):
        self.score += 1
        self.generic_visit(node)

    def visit_AsyncFor(self, node):
        self.score += 1
        self.generic_visit(node)

    def visit_While(self, node):
        self.score += 1
        self.generic_visit(node)

    def visit_ExceptHandler(self, node):
        self.score += 1
        self.generic_visit(node)

    def visit_IfExp(self, node):
        self.score += 1
        self.generic_visit(node)

    def visit_BoolOp(self, node):
        self.score += max(1, len(node.values) - 1)
        self.generic_visit(node)

    def visit_Match(self, node):  # Python 3.10+
        self.score += max(1, len(node.cases))
        self.generic_visit(node)


def _complexity(node: ast.AST) -> int:
    visitor = _Complexity(node)
    visitor.visit(node)
    return visitor.score


def _iter_functions(tree: ast.AST):
    for node in ast.walk(tree):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)):
            yield node


def _function_name(node) -> str:
    return getattr(node, "name", "<function>")


def _analyze_python(snapshot: Snapshot, info: FileInfo) -> dict[str, Any]:
    text = snapshot.read(info)
    result = {
        "issues": [], "functions": 0, "complexities": [], "max_complexity": 0,
        "large_functions": 0, "unused_imports": 0, "parse_error": False,
    }
    try:
        tree = ast.parse(text, filename=info.path)
    except (SyntaxError, ValueError) as exc:
        line = getattr(exc, "lineno", None) or 1
        result["issues"].append(make_issue(
            category="quality", severity="low",
            title="Python file could not be parsed",
            description=f"AST analysis was skipped: {exc.__class__.__name__}.",
            remediation="Fix the syntax error so deeper analysis can run.",
            file=info.path, line=line, confidence="confirmed",
            tags=["syntax-error"],
        ))
        result["parse_error"] = True
        return result

    for node in _iter_functions(tree):
        result["functions"] += 1
        complexity = _complexity(node)
        result["complexities"].append(complexity)
        result["max_complexity"] = max(result["max_complexity"], complexity)
        end = getattr(node, "end_lineno", None) or node.lineno
        length = end - node.lineno + 1
        if length > MAX_FUNCTION_LINES:
            result["large_functions"] += 1
            severity = "high" if length > MAX_FUNCTION_LINES * 2 else "medium"
            result["issues"].append(make_issue(
                category="maintainability", severity=severity,
                title=f"Long function: {_function_name(node)}()",
                description=f"The function spans {length} lines, making it hard to test and review.",
                remediation="Extract cohesive steps into smaller functions and add focused tests.",
                file=info.path, line=node.lineno,
                evidence=f"{length} lines · complexity {complexity}",
                confidence="confirmed", tags=["long-function"],
                meta={"lines": length, "complexity": complexity},
            ))
        if complexity > MAX_COMPLEXITY:
            severity = "high" if complexity > MAX_COMPLEXITY * 2 else "medium"
            result["issues"].append(make_issue(
                category="maintainability", severity=severity,
                title=f"High complexity: {_function_name(node)}()",
                description=f"Cyclomatic complexity is {complexity} (threshold {MAX_COMPLEXITY}).",
                remediation="Split branches, use early returns, and cover each path with tests.",
                file=info.path, line=node.lineno,
                evidence=f"complexity {complexity}",
                confidence="confirmed", tags=["complexity"],
                meta={"complexity": complexity},
            ))
        args = getattr(node.args, "args", []) + getattr(node.args, "posonlyargs", [])
        if args and getattr(args[0], "arg", "") in {"self", "cls"}:
            args = args[1:]
        param_count = len(args) + len(getattr(node.args, "kwonlyargs", []))
        if param_count > 6:
            result["issues"].append(make_issue(
                category="quality", severity="low",
                title=f"Too many parameters: {_function_name(node)}()",
                description=f"{param_count} parameters make call sites error-prone.",
                remediation="Group related parameters into a dataclass or configuration object.",
                file=info.path, line=node.lineno,
                evidence=f"{param_count} parameters",
                confidence="confirmed", tags=["parameters"],
            ))

        defaults = getattr(node.args, "defaults", [])
        for default in defaults:
            if isinstance(default, (ast.List, ast.Dict, ast.Set)):
                result["issues"].append(make_issue(
                    category="quality", severity="medium",
                    title=f"Mutable default argument in {_function_name(node)}()",
                    description="A mutable default is shared between calls and can leak state.",
                    remediation="Use None as the default and create a new container inside the function.",
                    file=info.path, line=node.lineno,
                    evidence="Mutable list/dict/set used as a default value.",
                    confidence="confirmed", tags=["mutable-default"],
                ))

    if not info.path.endswith("__init__.py"):
        unused = _unused_python_imports(tree, text)
        result["unused_imports"] = len(unused)
        for name, line, statement in unused[:15]:
            result["issues"].append(make_issue(
                category="quality", severity="low",
                title=f"Unused import: {name}",
                description="The imported name is never referenced in this module.",
                remediation=f"Remove `{statement}` or use the symbol.",
                file=info.path, line=line,
                evidence=statement,
                confidence="potential", tags=["unused-import"],
                meta={"symbol": name, "line": line, "statement": statement},
                snippet=statement,
            ))
    return result


def _unused_python_imports(tree: ast.AST, text: str) -> list[tuple[str, int, str]]:
    noqa_lines = {number for number, line in enumerate(text.splitlines(), 1)
                  if "# noqa" in line.lower()}
    imported: list[tuple[str, int, str]] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.Import):
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name.split(".")[0]
                if node.lineno not in noqa_lines:
                    imported.append((bound, node.lineno, f"import {alias.name}"))
        elif isinstance(node, ast.ImportFrom):
            if node.module == "__future__":
                continue
            for alias in node.names:
                if alias.name == "*":
                    continue
                bound = alias.asname or alias.name
                statement = f"from {'.' * node.level}{node.module or ''} import {alias.name}"
                if node.lineno not in noqa_lines:
                    imported.append((bound, node.lineno, statement))

    used: set[str] = set()
    for node in ast.walk(tree):
        if isinstance(node, ast.Name):
            used.add(node.id)
        elif isinstance(node, ast.Attribute):
            base = node
            while isinstance(base, ast.Attribute):
                base = base.value
            if isinstance(base, ast.Name):
                used.add(base.id)
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            # __all__ = ["name"] counts as an intentional re-export.
            used.add(node.value)
    return [(name, line, statement) for name, line, statement in imported if name not in used]


JS_IMPORT = re.compile(
    r"""^\s*import\s+(?:type\s+)?(?P<body>[^'";]+?)\s+from\s+['"][^'"]+['"]""",
    re.MULTILINE,
)


def _js_import_names(body: str) -> list[str]:
    names: list[str] = []
    body = body.strip()
    named = re.search(r"\{([^}]*)\}", body, re.S)
    if named:
        for piece in named.group(1).split(","):
            piece = re.sub(r"^type\s+", "", piece.strip())
            if not piece:
                continue
            names.append(piece.split(" as ")[-1].strip())
    prefix = body[: named.start()] if named else body
    for piece in prefix.split(","):
        piece = piece.strip().replace("* as ", "").strip()
        if piece and re.fullmatch(r"[A-Za-z_$][\w$]*", piece):
            names.append(piece)
    return [name for name in names if name]


def _analyze_javascript(snapshot: Snapshot, info: FileInfo) -> dict[str, Any]:
    text = snapshot.read(info)
    result = {"issues": [], "functions": 0, "complexities": [], "max_complexity": 0,
              "large_functions": 0, "unused_imports": 0, "parse_error": False}
    for match in JS_IMPORT.finditer(text):
        for name in _js_import_names(match.group("body")):
            if not re.search(rf"(?<![\w$]){re.escape(name)}(?![\w$])",
                             text[: match.start()] + text[match.end():]):
                line = text.count("\n", 0, match.start()) + 1
                statement = match.group(0).strip()[:160]
                result["unused_imports"] += 1
                result["issues"].append(make_issue(
                    category="quality", severity="low",
                    title=f"Unused import: {name}",
                    description="The imported binding is never referenced in this module.",
                    remediation=f"Remove `{name}` from the import or use it.",
                    file=info.path, line=line, evidence=statement,
                    confidence="potential", tags=["unused-import"],
                    meta={"symbol": name, "line": line, "statement": statement},
                    snippet=statement,
                ))

    if re.search(r"\bconsole\.(log|debug)\s*\(", text):
        line = re.search(r"\bconsole\.(log|debug)\s*\(", text)
        assert line is not None
        result["issues"].append(make_issue(
            category="quality", severity="info", title="Debug console statement left in source",
            description="console.log/debug output can leak data and adds noise in production.",
            remediation="Remove it or route messages through a leveled logger.",
            file=info.path, line=text.count("\n", 0, line.start()) + 1,
            evidence="console statement", confidence="potential", tags=["debug"],
        ))
    loose = re.search(r"[^=!<>]==[^=]", text)
    if loose:
        result["issues"].append(make_issue(
            category="quality", severity="low", title="Loose equality comparison",
            description="`==` performs type coercion; prefer `===` unless coercion is intended.",
            remediation="Use strict equality (`===` / `!==`).",
            file=info.path, line=text.count("\n", 0, loose.start()) + 1,
            evidence=loose.group(0), confidence="potential", tags=["strict-equality"],
        ))
    return result


def _duplicates(snapshot: Snapshot) -> tuple[list[Issue], int]:
    windows: dict[str, list[tuple[str, int, int]]] = defaultdict(list)
    processed_bytes = 0
    for info in snapshot.sources():
        if info.size > 300_000 or processed_bytes > 15_000_000:
            continue
        text = snapshot.read(info)
        if not text:
            continue
        processed_bytes += len(text)
        normalized: list[tuple[int, str]] = []
        for number, line in enumerate(text.splitlines(), 1):
            stripped = line.strip()
            if not stripped or stripped.startswith(("#", "//", "/*", "*", "--")):
                continue
            stripped = re.sub(r"\s+", " ", stripped)
            normalized.append((number, stripped))
        for index in range(len(normalized) - DUPLICATE_WINDOW + 1):
            chunk = normalized[index:index + DUPLICATE_WINDOW]
            content = "\n".join(item[1] for item in chunk)
            if len(content) < 120:
                continue
            windows[content].append((info.path, chunk[0][0], chunk[-1][0]))

    groups = [group for group in windows.values() if len({item[0] for item in group}) > 1]
    groups.sort(key=len, reverse=True)
    issues: list[Issue] = []
    duplicated_lines = 0
    for group in groups:
        duplicated_lines += len(group) * DUPLICATE_WINDOW
        if len(issues) >= MAX_DUPLICATES:
            continue
        first = group[0]
        second = group[1]
        issues.append(make_issue(
            category="maintainability", severity="medium",
            title="Duplicated code block",
            description=(f"{len(group)} copies of an {DUPLICATE_WINDOW}-line block were found. "
                         "Duplicated logic drifts apart and multiplies bug fixes."),
            remediation="Extract the shared block into one function/module and call it from each site.",
            file=first[0], line=first[1],
            evidence=f"Also at {second[0]}:{second[1]}",
            confidence="potential", tags=["duplication"],
            meta={"occurrences": len(group), "locations": [
                {"file": item[0], "line": item[1]} for item in group[:5]
            ]},
        ))
    return issues, duplicated_lines



def _ruff(snapshot: Snapshot) -> list[Issue]:
    """Optional Ruff adapter for rules that are tedious to implement by hand."""
    exe = shutil.which("ruff")
    if not exe:
        return []
    try:
        result = subprocess.run(
            [exe, "check", "--no-cache", "--output-format", "json",
             "--select", "E722,F841", str(snapshot.root)],
            capture_output=True, text=True, timeout=30, check=False,
        )
        findings = json.loads(result.stdout or "[]")
    except (OSError, subprocess.SubprocessError, json.JSONDecodeError):
        return []
    if not isinstance(findings, list):
        return []
    issues: list[Issue] = []
    for item in findings[:20]:
        if not isinstance(item, dict):
            continue
        code = str(item.get("code") or "")
        location = ((item.get("location") or {}).get("row"))
        filename = str((item.get("filename") or ""))
        try:
            relative_path = str(Path(filename).resolve().relative_to(snapshot.root.resolve()))
        except (OSError, ValueError):
            relative_path = Path(filename).name
        title = {
            "E722": "Bare except clause (Ruff E722)",
            "F841": "Unused local variable (Ruff F841)",
        }.get(code, f"Ruff {code or 'finding'}")
        issues.append(make_issue(
            category="quality", severity="low", title=title,
            description=str(item.get("message") or "Ruff reported a lint issue.")[:400],
            remediation="Remove the unused binding or catch a specific exception.",
            file=relative_path.replace("\\", "/"), line=location if isinstance(location, int) else None,
            confidence="confirmed", tags=["ruff", code] if code else ["ruff"],
        ))
    return issues

def analyze_quality(snapshot: Snapshot) -> dict[str, Any]:
    quality_issues: list[Issue] = []
    maintainability_issues: list[Issue] = []
    functions = 0
    complexities: list[int] = []
    large_functions = 0
    unused_imports = 0

    for index, info in enumerate(snapshot.sources()):
        if index >= 1200:
            break
        if info.language == "Python":
            result = _analyze_python(snapshot, info)
        elif info.language in {"JavaScript", "TypeScript"}:
            result = _analyze_javascript(snapshot, info)
        else:
            continue

        functions += result["functions"]
        complexities += result["complexities"]
        large_functions += result["large_functions"]
        unused_imports += result["unused_imports"]
        for issue in result["issues"]:
            if issue.category == "maintainability":
                maintainability_issues.append(issue)
            else:
                quality_issues.append(issue)

        if info.lines > MAX_FILE_LINES:
            maintainability_issues.append(make_issue(
                category="maintainability",
                severity="high" if info.lines > MAX_FILE_LINES * 2 else "medium",
                title="Oversized source file",
                description=f"{info.lines} lines in one file. Large files hide coupling and slow reviews.",
                remediation="Split the file by responsibility and keep modules focused.",
                file=info.path, evidence=f"{info.lines} lines",
                confidence="confirmed", tags=["large-file"],
                meta={"lines": info.lines},
            ))

    duplicate_issues, duplicated_lines = _duplicates(snapshot)
    maintainability_issues += duplicate_issues
    ruff_issues = _ruff(snapshot)
    quality_issues += ruff_issues

    avg_complexity = round(sum(complexities) / len(complexities), 1) if complexities else 0
    max_complexity = max(complexities) if complexities else 0

    quality_penalty = min(60, len(quality_issues) * 4)
    quality_score = max(0, 100 - quality_penalty)

    # Maintainability is a ratio, not a raw finding count: a large codebase with
    # a handful of complex functions should not collapse to 25/100. Each signal
    # is scaled against a documented tolerance so the score stays comparable
    # between small and large repositories.
    source_files = max(1, len(snapshot.sources()))
    source_lines = max(1, sum(info.lines for info in snapshot.sources()))
    complexity_findings = sum(1 for issue in maintainability_issues if "complexity" in issue.tags)
    large_file_findings = sum(1 for issue in maintainability_issues if "large-file" in issue.tags)
    total_functions = max(1, functions)
    maintainability_penalty = (
        40 * min(1.0, complexity_findings / total_functions / 0.25)
        + 25 * min(1.0, large_functions / total_functions / 0.15)
        + 20 * min(1.0, duplicated_lines / source_lines / 0.10)
        + 15 * min(1.0, large_file_findings / source_files / 0.10)
    )
    maintainability_score = max(0, round(100 - maintainability_penalty))

    all_issues = quality_issues + maintainability_issues
    return {
        "score": quality_score,
        "maintainability_score": maintainability_score,
        "issues": all_issues,
        "quality_issues": quality_issues,
        "maintainability_issues": maintainability_issues,
        "functions": functions,
        "avg_complexity": avg_complexity,
        "max_complexity": max_complexity,
        "unused_imports": unused_imports,
        "duplicated_lines": duplicated_lines,
        "large_functions": large_functions,
        "summary": (
            f"{len(all_issues)} quality/maintainability findings across {functions} functions."
            if all_issues else "No duplicate blocks, long functions or unused imports detected."
        ),
        "ruff": bool(shutil.which("ruff")),
    }
