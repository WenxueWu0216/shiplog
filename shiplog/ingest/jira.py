"""Jira Cloud ingestion: issues, epics and fix versions via the REST API v3."""

from __future__ import annotations

from typing import Any, Protocol

import httpx

from shiplog.schemas import IngestBundle, MilestoneSource, TeamConfig, WorkItem
from shiplog.timeutil import parse_date, parse_dt

FIELDS = [
    "summary", "status", "issuetype", "created", "resolutiondate", "assignee", "reporter",
    "labels", "fixVersions", "parent", "description", "priority", "duedate",
]


class JiraAPI(Protocol):
    base_url: str

    def search(self, jql: str, fields: list[str]) -> list[dict]: ...

    def versions(self, project: str) -> list[dict]: ...


class JiraRestAPI:
    """Minimal Jira Cloud client (basic auth with an API token)."""

    def __init__(self, base_url: str, email: str, api_token: str, client: httpx.Client | None = None,
                 max_pages: int = 50) -> None:
        self.base_url = base_url.rstrip("/")
        self.client = client or httpx.Client(timeout=30.0)
        self.auth = (email, api_token)
        self.max_pages = max_pages

    def search(self, jql: str, fields: list[str]) -> list[dict]:
        # /search/jql paginates with nextPageToken (the older startAt-based /search is deprecated).
        issues: list[dict] = []
        token: str | None = None
        for _ in range(self.max_pages):
            params: dict[str, Any] = {"jql": jql, "fields": ",".join(fields), "maxResults": 100}
            if token:
                params["nextPageToken"] = token
            resp = self.client.get(f"{self.base_url}/rest/api/3/search/jql", params=params, auth=self.auth)
            resp.raise_for_status()
            data = resp.json()
            issues.extend(data.get("issues", []))
            token = data.get("nextPageToken")
            if data.get("isLast", True) or not token:
                break
        return issues

    def versions(self, project: str) -> list[dict]:
        resp = self.client.get(f"{self.base_url}/rest/api/3/project/{project}/versions", auth=self.auth)
        resp.raise_for_status()
        return resp.json()


def adf_to_text(node: Any) -> str:
    """Flatten an Atlassian Document Format tree into plain text."""
    if node is None:
        return ""
    if isinstance(node, str):
        return node
    if isinstance(node, list):
        return "".join(adf_to_text(n) for n in node)
    text = node.get("text", "")
    children = adf_to_text(node.get("content", []))
    sep = "\n" if node.get("type") in {"paragraph", "heading", "listItem"} else ""
    return f"{text}{children}{sep}"


def _name(person: dict | None) -> str:
    return (person or {}).get("displayName", "") if isinstance(person, dict) else ""


def parse_issue(raw: dict, base_url: str, team_key: str) -> WorkItem:
    f = raw.get("fields", {})
    key = raw["key"]
    issue_type = ((f.get("issuetype") or {}).get("name") or "task").lower()
    status = f.get("status") or {}
    done = (status.get("statusCategory") or {}).get("key") == "done"
    parent = f.get("parent") or {}
    parent_type = (((parent.get("fields") or {}).get("issuetype")) or {}).get("name", "")
    return WorkItem(
        id=f"jira:{key}",
        key=key,
        source="jira",
        team_key=team_key,
        project=key.split("-")[0],
        title=f.get("summary", ""),
        kind=issue_type if issue_type in {"story", "bug", "task", "epic"} else "task",
        body=adf_to_text(f.get("description")).strip(),
        state="closed" if done else "open",
        status=status.get("name", ""),
        url=f"{base_url}/browse/{key}",
        author=_name(f.get("reporter")),
        assignee=_name(f.get("assignee")),
        created_at=parse_dt(f.get("created")),
        closed_at=parse_dt(f.get("resolutiondate")) if done else None,
        labels=list(f.get("labels") or []),
        epic_key=parent.get("key", "") if parent_type == "Epic" or not parent_type else "",
        fix_versions=[v["name"] for v in f.get("fixVersions") or []],
    )


def epic_milestone(item: WorkItem, raw: dict) -> MilestoneSource:
    f = raw.get("fields", {})
    return MilestoneSource(
        kind="jira_epic",
        title=item.title,
        team_key=item.team_key,
        ref=item.key,
        url=item.url,
        start_date=item.created_at.date() if item.created_at else None,
        due_date=parse_date(f.get("duedate")),
    )


def parse_version(raw: dict, project: str, team_key: str, base_url: str) -> MilestoneSource:
    return MilestoneSource(
        kind="jira_fix_version",
        title=raw["name"],
        team_key=team_key,
        ref=f"{project}:{raw.get('id', raw['name'])}",
        url=f"{base_url}/projects/{project}/versions/{raw.get('id', '')}",
        start_date=parse_date(raw.get("startDate")),
        due_date=parse_date(raw.get("releaseDate")),
    )


class JiraSource:
    def __init__(self, api: JiraAPI, teams: list[TeamConfig], lookback_days: int | None = 90) -> None:
        self.api = api
        self.teams = teams
        self.lookback_days = lookback_days

    def fetch(self) -> IngestBundle:
        bundle = IngestBundle(teams=list(self.teams))
        for team in self.teams:
            for project in team.jira_projects:
                jql = f'project = "{project}"'
                if self.lookback_days:
                    jql += f" AND updated >= -{self.lookback_days}d"
                jql += " ORDER BY updated DESC"
                for raw in self.api.search(jql, FIELDS):
                    item = parse_issue(raw, self.api.base_url, team.key)
                    if item.kind == "epic":
                        bundle.milestones.append(epic_milestone(item, raw))
                    bundle.work_items.append(item)
                for raw in self.api.versions(project):
                    bundle.milestones.append(parse_version(raw, project, team.key, self.api.base_url))
        return bundle
