"""End-to-end steps shared by the CLI, the API startup hook and the evaluation."""

from __future__ import annotations

from datetime import date

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from shiplog import db
from shiplog.config import Settings
from shiplog.ingest import ingest
from shiplog.linking import link
from shiplog.linking.progress import week_range
from shiplog.store import save
from shiplog.summarize import make_llm, summarize_week


def sync(session: Session, settings: Settings) -> dict[str, int]:
    bundle = ingest(settings)
    return save(session, bundle, link(bundle))


def activity_weeks(session: Session) -> list[date]:
    """Every ISO week (Monday) between the first and last recorded activity."""
    lo = session.scalar(select(func.min(db.PullRequest.created_at)))
    hi_candidates = [
        session.scalar(select(func.max(db.PullRequest.merged_at))),
        session.scalar(select(func.max(db.PullRequest.created_at))),
        session.scalar(select(func.max(db.WorkItem.closed_at))),
    ]
    hi = max((h for h in hi_candidates if h), default=None)
    if lo is None or hi is None:
        return []
    return week_range(lo.date(), hi.date())


def report_weeks(session: Session, count: int = 10) -> list[date]:
    """The most recent `count` complete-or-current weeks of activity."""
    return activity_weeks(session)[-count:]


def summarize_all(session: Session, settings: Settings, weeks: list[date] | None = None,
                  use_judge: bool = False) -> list[db.Summary]:
    llm = make_llm(settings)
    weeks = weeks or report_weeks(session)
    rows = []
    for team in session.scalars(select(db.Team).order_by(db.Team.key)):
        for week in weeks:
            rows.append(summarize_week(session, llm, team.key, week, use_judge or settings.verify_judge))
    return rows
