"""Persist an ingested and linked bundle into the database (full refresh of source data)."""

from __future__ import annotations

from sqlalchemy import delete
from sqlalchemy.orm import Session

from shiplog import db
from shiplog.linking import LinkResult
from shiplog.schemas import IngestBundle


def save(session: Session, bundle: IngestBundle, result: LinkResult) -> dict[str, int]:
    for model in (db.Link, db.Commit, db.PullRequest, db.WorkItem, db.Milestone):
        session.execute(delete(model))
    session.flush()

    for team in bundle.teams:
        session.merge(db.Team(key=team.key, name=team.name, github_repos=team.github_repos,
                              jira_projects=team.jira_projects, members=team.members))
    session.flush()

    for ms in result.milestones.values():
        session.add(db.Milestone(key=ms.key, title=ms.title, team_key=ms.team_key, sources=ms.sources,
                                 start_date=ms.start_date, due_date=ms.due_date))
    session.flush()

    for w in bundle.work_items:
        a = result.item_milestones.get(w.key)
        session.add(db.WorkItem(
            id=w.id, key=w.key, source=w.source, team_key=w.team_key, project=w.project, title=w.title,
            kind=w.kind, body=w.body, state=w.state, status=w.status, url=w.url, author=w.author,
            assignee=w.assignee, created_at=w.created_at, closed_at=w.closed_at, labels=w.labels,
            milestone_key=a.milestone_key if a else None, milestone_via=a.via if a else "",
        ))
    for p in bundle.pull_requests:
        a = result.pr_milestones.get(p.key)
        session.add(db.PullRequest(
            id=p.id, key=p.key, repo=p.repo, number=p.number, team_key=p.team_key, title=p.title, body=p.body,
            branch=p.branch, state=p.state, author=p.author, url=p.url, created_at=p.created_at,
            merged_at=p.merged_at, closed_at=p.closed_at, additions=p.additions, deletions=p.deletions,
            milestone_key=a.milestone_key if a else None, milestone_via=a.via if a else "",
        ))
    for c in bundle.commits:
        a = result.commit_milestones.get(c.key)
        session.add(db.Commit(
            id=c.id, key=c.key, sha=c.sha, repo=c.repo, team_key=c.team_key, message=c.message, author=c.author,
            url=c.url, committed_at=c.committed_at, pr_key=result.commit_prs.get(c.key),
            milestone_key=a.milestone_key if a else None, milestone_via=a.via if a else "",
        ))
    for link in result.links:
        session.add(db.Link(src_key=link.src, dst_key=link.dst, kind=link.kind, evidence=link.evidence))
    session.commit()
    return {
        "teams": len(bundle.teams),
        "milestones": len(result.milestones),
        "work_items": len(bundle.work_items),
        "pull_requests": len(bundle.pull_requests),
        "commits": len(bundle.commits),
        "links": len(result.links),
    }
