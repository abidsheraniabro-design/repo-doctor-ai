from __future__ import annotations

import json
from pathlib import Path

from repo_doctor import action, cli

SAMPLE = Path(__file__).resolve().parents[2] / "samples" / "vulnerable-demo"


def test_cli_scans_local_folder_as_json(capsys):
    code = cli.main(["scan", str(SAMPLE), "--offline", "--no-save", "--format", "json"])
    assert code == 0
    payload = json.loads(capsys.readouterr().out)
    assert 0 <= payload["overall"] <= 100
    assert payload["issues"]
    assert payload["metrics"]["offline"] is True


def test_cli_summary_is_human_readable(capsys):
    code = cli.main(["scan", str(SAMPLE), "--offline", "--no-save"])
    assert code == 0
    output = capsys.readouterr().out
    assert "Health:" in output
    assert "Categories:" in output
    assert "Report ID" not in output  # --no-save must not advertise a share id


def test_cli_saves_and_reads_a_report(capsys):
    assert cli.main(["scan", str(SAMPLE), "--offline", "--format", "json"]) == 0
    first = json.loads(capsys.readouterr().out)
    assert cli.main(["report", first["id"], "--format", "markdown"]) == 0
    markdown = capsys.readouterr().out
    assert f"{first['overall']}/100" in markdown
    assert cli.main(["badge", first["id"], "--output",
                     str(Path(__file__).parent / "_badge.svg")]) == 0
    badge = (Path(__file__).parent / "_badge.svg").read_text(encoding="utf-8")
    (Path(__file__).parent / "_badge.svg").unlink()
    assert badge.startswith("<svg")


def test_cli_rejects_missing_path(capsys):
    code = cli.main(["scan", "./definitely-missing-folder"])
    assert code == 2
    assert "not found" in capsys.readouterr().err.lower()


def test_action_writes_markdown_and_github_outputs(tmp_path, monkeypatch, capsys):
    output = tmp_path / "report.md"
    summary = tmp_path / "summary.md"
    gh_output = tmp_path / "output.txt"
    monkeypatch.setenv("GITHUB_STEP_SUMMARY", str(summary))
    monkeypatch.setenv("GITHUB_OUTPUT", str(gh_output))
    code = action.main([
        "--target", str(SAMPLE), "--offline", "--output", str(output),
    ])
    assert code == 0
    assert "Repo Doctor AI:" in summary.read_text(encoding="utf-8")
    assert "score=" in gh_output.read_text(encoding="utf-8")
    assert "Repo Doctor AI" in output.read_text(encoding="utf-8")


def test_action_fail_under_returns_nonzero(tmp_path, monkeypatch, capsys):
    monkeypatch.delenv("GITHUB_STEP_SUMMARY", raising=False)
    monkeypatch.delenv("GITHUB_OUTPUT", raising=False)
    code = action.main([
        "--target", str(SAMPLE), "--offline",
        "--output", str(tmp_path / "report.md"), "--fail-under", "101",
    ])
    assert code == 1
