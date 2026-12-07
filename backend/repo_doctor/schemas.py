"""Request/response schemas for the FastAPI layer (Pydantic 1 and 2 compatible).

These are imported only by the FastAPI app, never by the analysis core.
"""

from __future__ import annotations

from typing import Any

from pydantic import BaseModel, Field


class ScanUrlRequest(BaseModel):
    url: str = Field(min_length=8, max_length=300)
    branch: str = Field(default="", max_length=120)


class ExplainRequest(BaseModel):
    issue_id: str = Field(min_length=1, max_length=200)


class FixRequest(BaseModel):
    consent: bool = False


class GitHubIssueRequest(BaseModel):
    confirm: bool = False


class ConfigResponse(BaseModel):
    name: str
    version: str
    ai: dict[str, Any]
    limits: dict[str, Any]
    github_write_enabled: bool
    github: dict[str, Any] = Field(default_factory=dict)
    supported_sources: list[str]
