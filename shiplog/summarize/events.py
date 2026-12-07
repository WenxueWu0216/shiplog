"""Select the week's citable events for a team and render them compactly for the LLM."""

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from shiplog import db
from shiplog.timeutil import in_week

MAX_EVENTS = 40
_PRIORITY = {"merged": 0, "closed": 1, "in_review": 2, "opened": 3, "closed_unmerged": 4}


@dataclass
class SourceEvent:
    key: str
    type: str  # pr | issue
    action: str  # merged | closed | opened | in_review | closed_unmerged
    title: str
    url: str
    day: date
    actor: str = ""
    kind: str = ""
    milestone: str = ""
    links: list[str] = field(default_factory=list)

    def render(self) -> str:
        label = "PR" if self.type == "pr" else (self.kind or "issue")
        parts = [f"[{self.key}] {label} {self.action}", self.day.isoformat(), self.actor or "-", f'"{self.title}"']
        if self.milestone:
            parts.append(f"milestone: {self.milestone}")
        if self.links:
            parts.append(f"links: {', '.join(self.links)}")
        return " | ".join(parts)


def _pr_event(pr, week: date, milestone: str, links: list[str]) -> SourceEvent | None:
    if pr.merged_at and in_week(pr.merged_at, week):
        action, when = "merged", pr.merged_at
    elif pr.state == "closed" and in_week(pr.closed_at, week):
        action, when = "closed_unmerged", pr.closed_at
    elif in_week(pr.created_at, week) and (pr.merged_at is None or pr.merged_at.date() >= week + timedelta(days=7)) \
            and pr.state != "closed":
        action, when = "in_review", pr.created_at
    else:
        return None
    return SourceEvent(pr.key, "pr", action, pr.title, pr.url, when.date(), pr.author, "", milestone, links)


def _issue_events(item, week: date, milestone: str, links: list[str]) -> list[SourceEvent]:
    if item.kind == "epic":
        return []
    actor = item.assignee or item.author
    if item.closed_at and in_week(item.closed_at, week):
        return [SourceEvent(item.key, "issue", "closed", item.title, item.url, item.closed_at.date(), actor,
                            item.kind, milestone, links)]
    if in_week(item.created_at, week):
        return [SourceEvent(item.key, "issue", "opened", item.title, item.url, item.created_at.date(),
                            item.author or actor, item.kind, milestone, links)]
    return []


def collect_events(session: Session, team_key: str, week: date) -> list[SourceEvent]:
    milestones = {m.key: m.title for m in session.scalars(select(db.Milestone).where(db.Milestone.team_key == team_key))}
    links: dict[str, list[str]] = {}
    for link in session.scalars(select(db.Link).where(db.Link.kind != "contains")):
        if "@" in link.src_key:  # commits are not citable events
            continue
        links.setdefault(link.src_key, []).append(link.dst_key)
        links.setdefault(link.dst_key, []).append(link.src_key)

    events: list[SourceEvent] = []
    for pr in session.scalars(select(db.PullRequest).where(db.PullRequest.team_key == team_key)):
        ev = _pr_event(pr, week, milestones.get(pr.milestone_key or "", ""), links.get(pr.key, []))
        if ev:
            events.append(ev)
    for item in session.scalars(select(db.WorkItem).where(db.WorkItem.team_key == team_key)):
        events.extend(_issue_events(item, week, milestones.get(item.milestone_key or "", ""), links.get(item.key, [])))

    events.sort(key=lambda e: (_PRIORITY[e.action], e.day, e.key))
    return events[:MAX_EVENTS]


def render_prompt(team_name: str, week: date, events: list[SourceEvent]) -> str:
    end = week + timedelta(days=6)
    lines = [f"Team: {team_name}", f"Week: {week.isoformat()} to {end.isoformat()}", "Events:"]
    lines.extend(e.render() for e in events)
    return "\n".join(lines)
