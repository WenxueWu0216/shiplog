"""Runtime settings, read from environment variables."""

from __future__ import annotations

import os
from dataclasses import dataclass, field
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def _env(name: str, default: str = "") -> str:
    value = os.getenv(name)
    return value if value not in (None, "") else default


@dataclass(frozen=True)
class Settings:
    database_url: str = field(default_factory=lambda: _env("DATABASE_URL", f"sqlite:///{ROOT / 'shiplog.db'}"))
    llm_mode: str = field(default_factory=lambda: _env("SHIPLOG_LLM", "mock"))
    model: str = field(default_factory=lambda: _env("SHIPLOG_MODEL", "claude-haiku-5-5"))
    cache_dir: Path = field(default_factory=lambda: Path(_env("SHIPLOG_CACHE_DIR", str(ROOT / ".cache" / "llm"))))
    source: str = field(default_factory=lambda: _env("SHIPLOG_SOURCE", "fixtures"))
    teams_file: Path = field(default_factory=lambda: Path(_env("SHIPLOG_TEAMS_FILE", str(ROOT / "fixtures" / "teams.json"))))
    fixtures_dir: Path = field(default_factory=lambda: Path(_env("SHIPLOG_FIXTURES_DIR", str(ROOT / "fixtures" / "data"))))
    lookback_days: int = field(default_factory=lambda: int(_env("SHIPLOG_LOOKBACK_DAYS", "90")))
    github_token: str = field(default_factory=lambda: _env("GITHUB_TOKEN"))
    jira_base_url: str = field(default_factory=lambda: _env("JIRA_BASE_URL"))
    jira_email: str = field(default_factory=lambda: _env("JIRA_EMAIL"))
    jira_api_token: str = field(default_factory=lambda: _env("JIRA_API_TOKEN"))
    verify_judge: bool = field(default_factory=lambda: _env("SHIPLOG_VERIFY_JUDGE", "0") == "1")
    auto_seed: bool = field(default_factory=lambda: _env("SHIPLOG_AUTO_SEED", "0") == "1")


def get_settings() -> Settings:
    return Settings()
