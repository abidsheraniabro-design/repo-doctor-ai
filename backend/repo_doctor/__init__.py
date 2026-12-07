"""Repo Doctor AI — real repository health analysis."""

__version__ = "1.0.0"

from .models import (AIFix, AIFixResponse, AnalysisBundle, CategoryScore, GitHubDraft,
                     Issue, ReadmeDraft, RepoInfo, ScanMetrics, ScanReport, jsonable)
from .orchestrator import (report_to_dict, scan_github, scan_path, scan_self,
                           scan_workspace, scan_zip)

__all__ = [
    "AIFix", "AIFixResponse", "AnalysisBundle", "CategoryScore", "GitHubDraft",
    "Issue", "ReadmeDraft", "RepoInfo", "ScanMetrics", "ScanReport", "jsonable",
    "report_to_dict", "scan_github", "scan_path", "scan_self", "scan_workspace",
    "scan_zip", "__version__",
]
