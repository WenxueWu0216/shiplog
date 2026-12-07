"""GitHub ingestion: pull requests, issues, commits and milestones via the REST API."""

from __future__ import annotations

import re
from datetime import datetime, timedelta
from typing import Any, Protocol

import httpx

from shiplog.schemas import Commit, IngestBundle, MilestoneSource, PullRequest, TeamConfig, WorkItem
from shiplog.timeutil import parse_date, parse_dt

API_URL = "https://api.github.com"
_NEXT_LINK = re.compile(r'<([^>]+)>;\s*rel="next"')


class GitHubAPI(Protocol):
    def list(self, path: str, params: dict[str, Any] | None = None) -> list[dict]: ...


class GitHubRestAPI:
    """Thin REST client that follows `Link: rel="next"` pagination."""

    def __init__(self, token: str = "", base_url: str = API_URL, client: httpx.Client | None = None,
                 max_pages: int = 20) -> None:
        headers = {"Accept": "application/vnd.github+json", "X-GitHub-Api-Version": "2022-11-28"}
        if token:
            headers["Authorization"] = f"Bearer {token}"
        self.client = client or httpx.Client(timeout=30.0)
        self.client.headers.update(headers)
        self.base_url = base_url.rstrip("/")
        self.max_pages = max_pages

    def list(self, path: str, params: dict[str, Any] | None = None) -> list[dict]:
        url: str | None = f"{self.base_url}{path}"
        query: dict[str, Any] | None = {"per_page": 100, **(params or {})}
        items: list[dict] = []
        for _ in range(self.max_pages):
            if url is None:
                break
            resp = self.client.get(url, params=query)
            resp.raise_for_status()
            data = resp.json()
            items.extend(data if isinstance(data, list) else [data])
            match = _NEXT_LINK.search(resp.headers.get("Link", ""))
            url = match.group(1) if match else None
            query = None  # the next link already carries the query string
        return items


def short_repo(full_name: str) -> str:
    return full_name.split("/", 1)[-1]


def _login(user: dict | None) -> str:
    return (user or {}).get("login", "") if isinstance(user, dict) else ""


def parse_milestone(raw: dict, repo: str, team_key: str) -> MilestoneSource:
    created = parse_dt(raw.get("created_at"))
    return MilestoneSource(
        kind="github_milestone",
        title=raw["title"],
        team_key=team_key,
        ref=f"{repo}:{raw['number']}",
        url=raw.get("html_url", ""),
        start_date=created.date() if created else None,
        due_date=parse_date(raw.get("due_on")),
    )


def parse_issue(raw: dict, repo: str, team_key: str) -> WorkItem | None:
    # The issues endpoint also returns pull requests; those are handled separately.
    if "pull_request" in raw:
        return None
    labels = [lbl["name"] if isinstance(lbl, dict) else str(lbl) for lbl in raw.get("labels") or []]
    kind = "bug" if "bug" in labels else "issue"
    key = f"{short_repo(repo)}#{raw['number']}"
    return WorkItem(
        id=f"{repo}#{raw['number']}",
        key=key,
        source="github",
        team_key=team_key,
        project=repo,
        title=raw.get("title", ""),
        kind=kind,
        body=raw.get("body") or "",
        state="closed" if raw.get("state") == "closed" else "open",
        status=raw.get("state", ""),
        url=raw.get("html_url", ""),
        author=_login(raw.get("user")),
        assignee=_login(raw.get("assignee")),
        created_at=parse_dt(raw.get("created_at")),
        closed_at=parse_dt(raw.get("closed_at")),
        labels=labels,
        gh_milestone=(raw.get("milestone") or {}).get("title", ""),
    )


def parse_pull(raw: dict, repo: str, team_key: str) -> PullRequest:
    merged_at = parse_dt(raw.get("merged_at"))
    if merged_at:
        state = "merged"
    elif raw.get("state") == "closed":
        state = "closed"
    else:
        state = "open"
    return PullRequest(
        id=f"{repo}#{raw['number']}",
        key=f"{short_repo(repo)}#{raw['number']}",
        repo=repo,
        number=raw["number"],
        team_key=team_key,
        title=raw.get("title", ""),
        body=raw.get("body") or "",
        branch=(raw.get("head") or {}).get("ref", ""),
        state=state,
        author=_login(raw.get("user")),
        url=raw.get("html_url", ""),
        created_at=parse_dt(raw.get("created_at")),
        merged_at=merged_at,
        closed_at=parse_dt(raw.get("closed_at")),
        additions=raw.get("additions", 0) or 0,
        deletions=raw.get("deletions", 0) or 0,
        gh_milestone=(raw.get("milestone") or {}).get("title", ""),
    )


def parse_commit(raw: dict, repo: str, team_key: str) -> Commit:
    info = raw.get("commit") or {}
    author = _login(raw.get("author")) or (info.get("author") or {}).get("name", "")
    return Commit(
        id=f"{repo}@{raw['sha']}",
        key=f"{short_repo(repo)}@{raw['sha'][:7]}",
        sha=raw["sha"],
        repo=repo,
        team_key=team_key,
        message=info.get("message", ""),
        author=author,
        url=raw.get("html_url", ""),
        committed_at=parse_dt((info.get("author") or {}).get("date")),
    )


class GitHubSource:
    def __init__(self, api: GitHubAPI, teams: list[TeamConfig], since: datetime | None = None,
                 fetch_pr_commits: bool = True) -> None:
        self.api = api
        self.teams = teams
        self.since = since
        self.fetch_pr_commits = fetch_pr_commits

    def fetch(self) -> IngestBundle:
        bundle = IngestBundle(teams=list(self.teams))
        for team in self.teams:
            for repo in team.github_repos:
                self._fetch_repo(repo, team.key, bundle)
        return bundle

    def _fetch_repo(self, repo: str, team_key: str, bundle: IngestBundle) -> None:
        since_iso = self.since.strftime("%Y-%m-%dT%H:%M:%SZ") if self.since else None
        base = f"/repos/{repo}"

        for raw in self.api.list(f"{base}/milestones", {"state": "all"}):
            bundle.milestones.append(parse_milestone(raw, repo, team_key))

        issue_params: dict[str, Any] = {"state": "all"}
        if since_iso:
            issue_params["since"] = since_iso
        for raw in self.api.list(f"{base}/issues", issue_params):
            item = parse_issue(raw, repo, team_key)
            if item:
                bundle.work_items.append(item)

        for raw in self.api.list(f"{base}/pulls", {"state": "all", "sort": "updated", "direction": "desc"}):
            pr = parse_pull(raw, repo, team_key)
            last_touch = pr.closed_at or pr.created_at
            if self.since and last_touch and last_touch < self.since and pr.state != "open":
                continue
            if self.fetch_pr_commits:
                pr.commit_shas = [c["sha"] for c in self.api.list(f"{base}/pulls/{pr.number}/commits")]
            bundle.pull_requests.append(pr)

        commit_params: dict[str, Any] = {}
        if since_iso:
            commit_params["since"] = since_iso
        for raw in self.api.list(f"{base}/commits", commit_params):
            bundle.commits.append(parse_commit(raw, repo, team_key))


def default_since(lookback_days: int, now: datetime | None = None) -> datetime:
    return (now or datetime.utcnow()) - timedelta(days=lookback_days)
