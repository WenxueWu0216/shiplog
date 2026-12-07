"""Connect PRs, commits and issues to each other and to canonical milestones.

Milestones come from three places that usually describe the same deliverable:
GitHub milestones, Jira epics and Jira fix versions. They are merged per team
by normalized title, then every item is assigned to one of them, recording
*why* (the evidence) so the dashboard can explain each link.
"""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import date

from shiplog.linking.refs import (
    closing_jira_keys,
    closing_refs,
    commit_pr_number,
    jira_keys,
    mentioned_refs,
    normalize_title,
)
from shiplog.schemas import IngestBundle


@dataclass
class CanonicalMilestone:
    key: str
    title: str
    team_key: str
    sources: list[dict] = field(default_factory=list)
    start_date: date | None = None
    due_date: date | None = None


@dataclass(frozen=True)
class LinkRecord:
    src: str
    dst: str
    kind: str  # closes | references | contains
    evidence: str


@dataclass(frozen=True)
class Assignment:
    milestone_key: str
    via: str


@dataclass
class LinkResult:
    milestones: dict[str, CanonicalMilestone] = field(default_factory=dict)
    links: list[LinkRecord] = field(default_factory=list)
    item_milestones: dict[str, Assignment] = field(default_factory=dict)
    pr_milestones: dict[str, Assignment] = field(default_factory=dict)
    commit_milestones: dict[str, Assignment] = field(default_factory=dict)
    commit_prs: dict[str, str] = field(default_factory=dict)

    def links_from(self, key: str) -> list[LinkRecord]:
        return [link for link in self.links if link.src == key]


def _milestone_key(team_key: str, title: str) -> str:
    return f"{team_key}:{normalize_title(title)}"


def build_milestones(bundle: IngestBundle) -> dict[str, CanonicalMilestone]:
    milestones: dict[str, CanonicalMilestone] = {}
    for src in bundle.milestones:
        key = _milestone_key(src.team_key, src.title)
        ms = milestones.get(key)
        if ms is None:
            ms = milestones[key] = CanonicalMilestone(key=key, title=src.title, team_key=src.team_key)
        # Prefer the GitHub spelling for display; it is what engineers see daily.
        if src.kind == "github_milestone":
            ms.title = src.title
        ms.sources.append({"kind": src.kind, "ref": src.ref, "url": src.url})
        if src.start_date and (ms.start_date is None or src.start_date < ms.start_date):
            ms.start_date = src.start_date
        if src.due_date and (ms.due_date is None or src.due_date > ms.due_date):
            ms.due_date = src.due_date
    return milestones


def link(bundle: IngestBundle) -> LinkResult:
    result = LinkResult(milestones=build_milestones(bundle))
    projects = {p for t in bundle.teams for p in t.jira_projects}
    items_by_key = {w.key: w for w in bundle.work_items}
    gh_items = {(w.project, int(w.key.rsplit("#", 1)[1])): w for w in bundle.work_items if w.source == "github"}
    epic_to_ms = {
        s.ref: _milestone_key(s.team_key, s.title) for s in bundle.milestones if s.kind == "jira_epic"
    }

    def lookup(team_key: str, title: str) -> str | None:
        key = _milestone_key(team_key, title)
        return key if title and key in result.milestones else None

    # 1. Issues -> milestones (explicit metadata only).
    for item in bundle.work_items:
        if item.kind == "epic" and item.key in epic_to_ms:
            result.item_milestones[item.key] = Assignment(epic_to_ms[item.key], "is_epic")
            continue
        candidates = [
            (lookup(item.team_key, item.gh_milestone), "github_milestone"),
            (epic_to_ms.get(item.epic_key), "jira_epic"),
            *[(lookup(item.team_key, v), "jira_fix_version") for v in item.fix_versions],
        ]
        for ms_key, via in candidates:
            if ms_key:
                result.item_milestones[item.key] = Assignment(ms_key, via)
                break

    # 2. PRs -> issues, then PRs -> milestones.
    for pr in bundle.pull_requests:
        text = f"{pr.title}\n{pr.body}"
        linked: list[str] = []

        def add(dst: str, kind: str, evidence: str) -> None:
            if dst not in linked:
                linked.append(dst)
                result.links.append(LinkRecord(pr.key, dst, kind, evidence))

        for ref in closing_refs(text, pr.repo):
            if ref in gh_items:
                add(gh_items[ref].key, "closes", "closing_keyword")
        for ref in mentioned_refs(text, pr.repo):
            if ref in gh_items:
                add(gh_items[ref].key, "references", "issue_mention")
        closing_jira = closing_jira_keys(text)
        for where, value in (("title", pr.title), ("branch", pr.branch), ("body", pr.body)):
            for key in jira_keys(value, projects):
                if key in items_by_key:
                    add(key, "closes" if key in closing_jira else "references", f"jira_key_in_{where}")

        own = lookup(pr.team_key, pr.gh_milestone)
        if own:
            result.pr_milestones[pr.key] = Assignment(own, "github_milestone")
        else:
            inherited = [result.item_milestones[k].milestone_key for k in linked if k in result.item_milestones]
            if inherited:
                ms_key = Counter(inherited).most_common(1)[0][0]
                source_item = next(k for k in linked if k in result.item_milestones
                                   and result.item_milestones[k].milestone_key == ms_key)
                result.pr_milestones[pr.key] = Assignment(ms_key, f"issue {source_item}")

    # 3. Commits -> PRs (squash/merge message or the PR commits API), then milestones.
    prs_by_number = {(p.repo, p.number): p for p in bundle.pull_requests}
    pr_by_sha = {sha: p for p in bundle.pull_requests for sha in p.commit_shas}
    for commit in bundle.commits:
        pr = None
        evidence = ""
        if found := commit_pr_number(commit.message):
            pr = prs_by_number.get((commit.repo, found[0]))
            evidence = found[1]
        if pr is None and commit.sha in pr_by_sha:
            pr, evidence = pr_by_sha[commit.sha], "pr_commits_api"
        if pr is not None:
            result.commit_prs[commit.key] = pr.key
            result.links.append(LinkRecord(pr.key, commit.key, "contains", evidence))
            if pr.key in result.pr_milestones:
                result.commit_milestones[commit.key] = Assignment(result.pr_milestones[pr.key].milestone_key,
                                                                  f"pr {pr.key}")
            continue
        for key in jira_keys(commit.message, projects):
            if key in items_by_key:
                result.links.append(LinkRecord(commit.key, key, "references", "jira_key_in_message"))
                if key in result.item_milestones and commit.key not in result.commit_milestones:
                    result.commit_milestones[commit.key] = Assignment(result.item_milestones[key].milestone_key,
                                                                      f"issue {key}")
    return result
