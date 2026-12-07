from __future__ import annotations

import os
from pathlib import Path

import pytest

from shiplog.config import Settings
from shiplog.ingest import ingest
from shiplog.linking import link
from shiplog.schemas import TeamConfig

ROOT = Path(__file__).resolve().parent.parent


@pytest.fixture(scope="session")
def settings(tmp_path_factory) -> Settings:
    cache = tmp_path_factory.mktemp("llm-cache")
    return Settings(
        database_url=os.getenv("TEST_DATABASE_URL", "sqlite:///:memory:"),
        llm_mode="mock",
        cache_dir=cache,
        source="fixtures",
        teams_file=ROOT / "fixtures" / "teams.json",
        fixtures_dir=ROOT / "fixtures" / "data",
    )


@pytest.fixture(scope="session")
def bundle(settings):
    return ingest(settings)


@pytest.fixture(scope="session")
def linked(bundle):
    return link(bundle)


@pytest.fixture
def team() -> TeamConfig:
    return TeamConfig(key="payments", name="Payments", github_repos=["acme/payments-api"], jira_projects=["PAY"],
                      members={"mchen": "Mei Chen"})
