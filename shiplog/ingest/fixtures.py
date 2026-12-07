"""File-backed stand-ins for the GitHub and Jira APIs (fixtures mode)."""

from __future__ import annotations

import json
import re
from pathlib import Path
from typing import Any

_REPO_PATH = re.compile(r"^/repos/([^/]+)/([^/]+)/(milestones|issues|pulls|commits)(?:/(\d+)/commits)?$")


class FixtureGitHubAPI:
    def __init__(self, root: Path) -> None:
        self.root = Path(root) / "github"

    def _load(self, owner: str, repo: str, name: str) -> Any:
        path = self.root / f"{owner}__{repo}" / name
        if not path.exists():
            return [] if name != "pr_commits.json" else {}
        return json.loads(path.read_text())

    def list(self, path: str, params: dict[str, Any] | None = None) -> list[dict]:
        match = _REPO_PATH.match(path)
        if not match:
            raise ValueError(f"No fixture for {path}")
        owner, repo, resource, pr_number = match.groups()
        if pr_number:
            shas = self._load(owner, repo, "pr_commits.json").get(pr_number, [])
            return [{"sha": sha} for sha in shas]
        # Fixtures are a fixed snapshot; query filters such as `since` are ignored.
        items = self._load(owner, repo, f"{resource}.json")
        return items


class FixtureJiraAPI:
    base_url = "https://acme-demo.atlassian.net"

    def __init__(self, root: Path) -> None:
        self.root = Path(root) / "jira"

    def search(self, jql: str, fields: list[str]) -> list[dict]:
        project = re.search(r'project = "([^"]+)"', jql)
        if not project:
            return []
        path = self.root / project.group(1) / "search.json"
        return json.loads(path.read_text())["issues"] if path.exists() else []

    def versions(self, project: str) -> list[dict]:
        path = self.root / project / "versions.json"
        return json.loads(path.read_text()) if path.exists() else []
