"""Ingestion entry points: build an IngestBundle from fixtures, GitHub and/or Jira."""

from __future__ import annotations

import json
from pathlib import Path

from shiplog.config import Settings
from shiplog.ingest.fixtures import FixtureGitHubAPI, FixtureJiraAPI
from shiplog.ingest.github import GitHubRestAPI, GitHubSource, default_since
from shiplog.ingest.jira import JiraRestAPI, JiraSource
from shiplog.schemas import IngestBundle, TeamConfig


def load_teams(path: Path) -> list[TeamConfig]:
    data = json.loads(Path(path).read_text())
    return [
        TeamConfig(
            key=t["key"],
            name=t["name"],
            github_repos=t.get("github_repos", []),
            jira_projects=t.get("jira_projects", []),
            members=t.get("members", {}),
        )
        for t in data["teams"]
    ]


def ingest(settings: Settings) -> IngestBundle:
    teams = load_teams(settings.teams_file)
    sources = {s.strip() for s in settings.source.split(",") if s.strip()}
    bundle = IngestBundle(teams=teams)

    if "fixtures" in sources:
        # Fixture data is a fixed snapshot, so no lookback filter is applied.
        bundle.extend(GitHubSource(FixtureGitHubAPI(settings.fixtures_dir), teams).fetch())
        bundle.extend(JiraSource(FixtureJiraAPI(settings.fixtures_dir), teams, lookback_days=None).fetch())
    if "github" in sources:
        if not settings.github_token:
            raise RuntimeError("SHIPLOG_SOURCE includes github but GITHUB_TOKEN is not set")
        api = GitHubRestAPI(settings.github_token)
        bundle.extend(GitHubSource(api, teams, since=default_since(settings.lookback_days)).fetch())
    if "jira" in sources:
        if not (settings.jira_base_url and settings.jira_email and settings.jira_api_token):
            raise RuntimeError("SHIPLOG_SOURCE includes jira but JIRA_BASE_URL/JIRA_EMAIL/JIRA_API_TOKEN are not set")
        api = JiraRestAPI(settings.jira_base_url, settings.jira_email, settings.jira_api_token)
        bundle.extend(JiraSource(api, teams, settings.lookback_days).fetch())
    return bundle
