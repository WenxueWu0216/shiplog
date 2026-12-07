"""Normalized records shared by ingestion, linking and storage.

Ingestion adapters turn raw GitHub/Jira payloads into these types, so the
rest of the pipeline never sees source-specific shapes.
"""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, datetime


@dataclass
class TeamConfig:
    key: str
    name: str
    github_repos: list[str] = field(default_factory=list)
    jira_projects: list[str] = field(default_factory=list)
    members: dict[str, str] = field(default_factory=dict)  # login -> display name


@dataclass
class MilestoneSource:
    """A milestone-like object found in a source system."""

    kind: str  # github_milestone | jira_epic | jira_fix_version
    title: str
    team_key: str
    ref: str  # e.g. "acme/payments-api:3", "PAY-100", "PAY:10002"
    url: str = ""
    start_date: date | None = None
    due_date: date | None = None


@dataclass
class WorkItem:
    id: str
    key: str
    source: str  # github | jira
    team_key: str
    project: str  # repo full name or Jira project key
    title: str
    kind: str = "issue"  # issue | story | bug | task | epic
    body: str = ""
    state: str = "open"  # open | closed
    status: str = ""
    url: str = ""
    author: str = ""
    assignee: str = ""
    created_at: datetime | None = None
    closed_at: datetime | None = None
    labels: list[str] = field(default_factory=list)
    gh_milestone: str = ""
    epic_key: str = ""
    fix_versions: list[str] = field(default_factory=list)


@dataclass
class PullRequest:
    id: str
    key: str
    repo: str
    number: int
    team_key: str
    title: str
    body: str = ""
    branch: str = ""
    state: str = "open"  # open | merged | closed
    author: str = ""
    url: str = ""
    created_at: datetime | None = None
    merged_at: datetime | None = None
    closed_at: datetime | None = None
    additions: int = 0
    deletions: int = 0
    gh_milestone: str = ""
    commit_shas: list[str] = field(default_factory=list)


@dataclass
class Commit:
    id: str
    key: str
    sha: str
    repo: str
    team_key: str
    message: str
    author: str = ""
    url: str = ""
    committed_at: datetime | None = None
    pr_number: int | None = None


@dataclass
class IngestBundle:
    teams: list[TeamConfig] = field(default_factory=list)
    milestones: list[MilestoneSource] = field(default_factory=list)
    work_items: list[WorkItem] = field(default_factory=list)
    pull_requests: list[PullRequest] = field(default_factory=list)
    commits: list[Commit] = field(default_factory=list)

    def extend(self, other: "IngestBundle") -> None:
        known = {t.key for t in self.teams}
        self.teams.extend(t for t in other.teams if t.key not in known)
        self.milestones.extend(other.milestones)
        self.work_items.extend(other.work_items)
        self.pull_requests.extend(other.pull_requests)
        self.commits.extend(other.commits)
