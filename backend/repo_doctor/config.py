"""Configuration for Repo Doctor AI. All values are environment-overridable."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

BACKEND_DIR = Path(__file__).resolve().parent.parent
PROJECT_ROOT = BACKEND_DIR.parent


def _int(name: str, default: int) -> int:
    try:
        return int(os.environ.get(name, default))
    except (TypeError, ValueError):
        return default


def _bool(name: str, default: bool = False) -> bool:
    value = os.environ.get(name)
    if value is None:
        return default
    return value.strip().lower() in {"1", "true", "yes", "on"}


@dataclass(frozen=True)
class Settings:
    app_name: str = "Repo Doctor AI"
    version: str = "1.0.0"

    db_path: Path = field(default_factory=lambda: Path(
        os.environ.get("RD_DB_PATH", PROJECT_ROOT / "data" / "repo_doctor.db")
    ))
    temp_root: Path = field(default_factory=lambda: Path(
        os.environ.get("RD_TEMP_ROOT", PROJECT_ROOT / "data" / "workspaces")
    ))
    frontend_dist: Path = field(default_factory=lambda: Path(
        os.environ.get("RD_FRONTEND_DIST", PROJECT_ROOT / "frontend" / "dist")
    ))
    repo_root: Path = field(default_factory=lambda: PROJECT_ROOT)

    max_upload_bytes: int = field(default_factory=lambda: _int("RD_MAX_UPLOAD_BYTES", 50 * 1024 * 1024))
    max_download_bytes: int = field(default_factory=lambda: _int("RD_MAX_DOWNLOAD_BYTES", 60 * 1024 * 1024))
    max_uncompressed_bytes: int = field(default_factory=lambda: _int("RD_MAX_UNCOMPRESSED_BYTES", 180 * 1024 * 1024))
    max_files: int = field(default_factory=lambda: _int("RD_MAX_FILES", 4000))
    max_file_bytes: int = field(default_factory=lambda: _int("RD_MAX_FILE_BYTES", 1_500_000))
    max_packages: int = field(default_factory=lambda: _int("RD_MAX_PACKAGES", 40))
    max_scan_seconds: int = field(default_factory=lambda: _int("RD_MAX_SCAN_SECONDS", 150))

    http_timeout: float = field(default_factory=lambda: float(os.environ.get("RD_HTTP_TIMEOUT", "20")))
    osv_timeout: float = field(default_factory=lambda: float(os.environ.get("RD_OSV_TIMEOUT", "8")))
    scan_ttl_days: int = field(default_factory=lambda: _int("RD_SCAN_TTL_DAYS", 30))
    max_concurrent_scans: int = field(default_factory=lambda: _int("RD_MAX_CONCURRENT_SCANS", 2))

    ai_provider: str = field(default_factory=lambda: os.environ.get("RD_AI_PROVIDER", "").strip().lower())
    ai_model: str = field(default_factory=lambda: os.environ.get("RD_AI_MODEL", "").strip())
    ai_base_url: str = field(default_factory=lambda: os.environ.get("RD_AI_BASE_URL", "").strip())
    ai_max_tokens: int = field(default_factory=lambda: _int("RD_AI_MAX_TOKENS", 3200))
    ai_timeout: float = field(default_factory=lambda: float(os.environ.get("RD_AI_TIMEOUT", "70")))

    public_base_url: str = field(default_factory=lambda: os.environ.get("RD_PUBLIC_BASE_URL", "").strip().rstrip("/"))
    github_token: str = field(default_factory=lambda: os.environ.get("GITHUB_TOKEN", "").strip())
    github_write_enabled: bool = field(
        default_factory=lambda: _bool("RD_GITHUB_WRITE", False) and bool(
            os.environ.get("GITHUB_TOKEN", "").strip()
        )
    )
    allow_self_scan: bool = field(default_factory=lambda: _bool("RD_ALLOW_SELF_SCAN", False))
    cors_origins: tuple[str, ...] = field(default_factory=lambda: tuple(
        item.strip() for item in os.environ.get(
            "RD_CORS_ORIGINS",
            "http://localhost:5173,http://127.0.0.1:5173,http://localhost:8000",
        ).split(",") if item.strip()
    ))

    user_agent: str = "RepoDoctorAI/1.0 (+https://github.com/abidsheraniabro-design/repo-doctor-ai)"

    def ensure_dirs(self) -> None:
        self.db_path.parent.mkdir(parents=True, exist_ok=True)
        self.temp_root.mkdir(parents=True, exist_ok=True)

    @property
    def ai_key(self) -> str:
        """Return the key for the selected provider without ever logging it."""
        mapping = {
            "openai": "OPENAI_API_KEY",
            "gemini": "GEMINI_API_KEY",
            "anthropic": "ANTHROPIC_API_KEY",
        }
        env = mapping.get(self.ai_provider)
        return os.environ.get(env, "").strip() if env else ""

    @property
    def ai_enabled(self) -> bool:
        if not self.ai_provider:
            return False
        if self.ai_provider == "ollama":
            return True
        return bool(self.ai_key)

    def public_ai_status(self) -> dict:
        provider = self.ai_provider or "disabled"
        model = self.ai_model or {
            "openai": "gpt-4o-mini",
            "gemini": "gemini-2.5-flash",
            "anthropic": "claude-3-5-haiku-latest",
            "ollama": "qwen2.5-coder:7b",
        }.get(self.ai_provider, "")
        return {
            "enabled": self.ai_enabled,
            "provider": provider,
            "model": model if self.ai_enabled else "",
            "consent_required": True,
            "message": (
                "AI provider configured. Source snippets are only sent with explicit consent."
                if self.ai_enabled
                else "No AI key configured. Static analysis and rule-based fixes still work."
            ),
        }


settings = Settings()
settings.ensure_dirs()
