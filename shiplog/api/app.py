"""FastAPI application: read endpoints for the dashboard plus on-demand summary generation."""

from __future__ import annotations

import json
from contextlib import asynccontextmanager
from datetime import date

from fastapi import Depends, FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import BaseModel
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from shiplog import db
from shiplog.config import ROOT, Settings, get_settings
from shiplog.linking.progress import milestone_progress, weekly_throughput
from shiplog.pipeline import activity_weeks, report_weeks, summarize_all, sync
from shiplog.summarize import make_llm, summarize_week

EVAL_RESULTS = ROOT / "eval" / "results.json"


class GenerateRequest(BaseModel):
    team: str
    week: date
    judge: bool = False


def _iso(value) -> str | None:
    return value.isoformat() if value else None


def create_app(settings: Settings | None = None) -> FastAPI:
    settings = settings or get_settings()
    engine = db.get_engine(settings.database_url)
    factory = db.session_factory(engine)

    @asynccontextmanager
    async def lifespan(app: FastAPI):
        db.init_db(engine)
        if settings.auto_seed:
            with factory() as session:
                if not session.scalar(select(func.count()).select_from(db.Team)):
                    sync(session, settings)
                    summarize_all(session, settings)
        yield

    app = FastAPI(title="ShipLog API", version="0.1.0", lifespan=lifespan)
    app.add_middleware(CORSMiddleware, allow_origins=["http://localhost:5173", "http://127.0.0.1:5173"],
                       allow_methods=["*"], allow_headers=["*"])

    def get_session():
        yield from db.iter_session(factory)

    def as_of(session: Session) -> date | None:
        """Data snapshot date: the newest activity, so fixture demos don't age into 'overdue'."""
        stamps = [session.scalar(select(func.max(col))) for col in
                  (db.PullRequest.merged_at, db.PullRequest.created_at, db.WorkItem.closed_at, db.WorkItem.created_at)]
        stamps = [s for s in stamps if s]
        return max(stamps).date() if stamps else None

    def team_or_404(session: Session, key: str) -> db.Team:
        team = session.get(db.Team, key)
        if team is None:
            raise HTTPException(404, f"Unknown team {key!r}")
        return team

    def milestone_payload(session: Session, ms: db.Milestone, today: date | None, team_names: dict) -> dict:
        items = session.scalars(select(db.WorkItem).where(db.WorkItem.milestone_key == ms.key)).all()
        prs = session.scalars(select(db.PullRequest).where(db.PullRequest.milestone_key == ms.key)).all()
        return {
            "key": ms.key, "title": ms.title, "team_key": ms.team_key, "team_name": team_names.get(ms.team_key, ""),
            "start_date": _iso(ms.start_date), "due_date": _iso(ms.due_date), "sources": ms.sources,
            "progress": milestone_progress(items, prs, ms.due_date, today),
        }

    def summary_payload(row: db.Summary) -> dict:
        return {"id": row.id, "team_key": row.team_key, "week_start": _iso(row.week_start), "model": row.model,
                "created_at": _iso(row.created_at), "sentences": row.sentences, "backed": row.backed,
                "total": row.total, "event_count": row.event_count}

    def team_payload(session: Session, team: db.Team) -> dict:
        items = session.scalars(select(db.WorkItem).where(db.WorkItem.team_key == team.key)).all()
        prs = session.scalars(select(db.PullRequest).where(db.PullRequest.team_key == team.key)).all()
        summaries = session.scalars(select(db.Summary).where(db.Summary.team_key == team.key)).all()
        planned = [i for i in items if i.milestone_key]
        merged = [p for p in prs if p.state == "merged"]
        backed, total = sum(s.backed for s in summaries), sum(s.total for s in summaries)
        return {
            "key": team.key, "name": team.name, "members": team.members, "github_repos": team.github_repos,
            "jira_projects": team.jira_projects,
            "milestones": session.scalar(select(func.count()).select_from(db.Milestone)
                                         .where(db.Milestone.team_key == team.key)),
            "progress": milestone_progress(planned, prs),
            "prs_merged": len(merged),
            "prs_linked_pct": round(100 * sum(1 for p in merged if p.milestone_key) / len(merged), 1) if merged else 0.0,
            "open_bugs": sum(1 for i in items if i.kind == "bug" and i.state == "open"),
            "backed_pct": round(100 * backed / total, 1) if total else None,
        }

    @app.get("/api/health")
    def health(session: Session = Depends(get_session)):
        return {"status": "ok", "llm_mode": settings.llm_mode,
                "model": make_llm(settings).model, "source": settings.source, "as_of": _iso(as_of(session))}

    @app.get("/api/teams")
    def teams(session: Session = Depends(get_session)):
        return [team_payload(session, t) for t in session.scalars(select(db.Team).order_by(db.Team.name))]

    @app.get("/api/teams/{key}")
    def team_detail(key: str, session: Session = Depends(get_session)):
        team = team_or_404(session, key)
        today = as_of(session)
        names = {team.key: team.name}
        milestones = session.scalars(select(db.Milestone).where(db.Milestone.team_key == key)
                                     .order_by(db.Milestone.start_date)).all()
        return {**team_payload(session, team),
                "milestone_list": [milestone_payload(session, m, today, names) for m in milestones]}

    @app.get("/api/milestones")
    def milestones(team: str | None = None, session: Session = Depends(get_session)):
        today = as_of(session)
        names = {t.key: t.name for t in session.scalars(select(db.Team))}
        query = select(db.Milestone).order_by(db.Milestone.start_date, db.Milestone.title)
        if team:
            team_or_404(session, team)
            query = query.where(db.Milestone.team_key == team)
        return [milestone_payload(session, m, today, names) for m in session.scalars(query)]

    @app.get("/api/milestones/{key}")
    def milestone_detail(key: str, session: Session = Depends(get_session)):
        ms = session.get(db.Milestone, key)
        if ms is None:
            raise HTTPException(404, f"Unknown milestone {key!r}")
        names = {t.key: t.name for t in session.scalars(select(db.Team))}
        items = session.scalars(select(db.WorkItem).where(db.WorkItem.milestone_key == key)
                                .order_by(db.WorkItem.created_at)).all()
        prs = session.scalars(select(db.PullRequest).where(db.PullRequest.milestone_key == key)
                              .order_by(db.PullRequest.created_at)).all()
        return {
            **milestone_payload(session, ms, as_of(session), names),
            "items": [{"key": i.key, "title": i.title, "kind": i.kind, "state": i.state, "status": i.status,
                       "url": i.url, "assignee": i.assignee, "via": i.milestone_via,
                       "closed_at": _iso(i.closed_at)} for i in items if i.kind != "epic"],
            "pull_requests": [{"key": p.key, "title": p.title, "state": p.state, "url": p.url, "author": p.author,
                               "via": p.milestone_via, "merged_at": _iso(p.merged_at)} for p in prs],
        }

    @app.get("/api/weeks")
    def weeks(session: Session = Depends(get_session)):
        return [w.isoformat() for w in report_weeks(session)]

    @app.get("/api/throughput")
    def throughput(team: str | None = None, session: Session = Depends(get_session)):
        def scoped(model):
            q = select(model)
            return q.where(model.team_key == team) if team else q

        if team:
            team_or_404(session, team)
        return weekly_throughput(session.scalars(scoped(db.WorkItem)).all(),
                                 session.scalars(scoped(db.PullRequest)).all(),
                                 session.scalars(scoped(db.Commit)).all(),
                                 activity_weeks(session)[-10:])

    @app.get("/api/summaries")
    def summaries(team: str | None = None, week: date | None = None, session: Session = Depends(get_session)):
        query = select(db.Summary).order_by(db.Summary.week_start.desc(), db.Summary.team_key)
        if team:
            query = query.where(db.Summary.team_key == team)
        if week:
            query = query.where(db.Summary.week_start == week)
        return [summary_payload(r) for r in session.scalars(query)]

    @app.post("/api/summaries/generate")
    def generate(req: GenerateRequest, session: Session = Depends(get_session)):
        team_or_404(session, req.team)
        if req.week.weekday() != 0:
            raise HTTPException(422, "week must be a Monday (ISO week start)")
        row = summarize_week(session, make_llm(settings), req.team, req.week, req.judge or settings.verify_judge)
        return summary_payload(row)

    @app.get("/api/eval")
    def evaluation(session: Session = Depends(get_session)):
        if not EVAL_RESULTS.exists():
            raise HTTPException(404, "No evaluation has been run yet (python -m shiplog eval)")
        data = json.loads(EVAL_RESULTS.read_text())
        rows = session.scalars(select(db.Summary)).all()
        backed, total = sum(r.backed for r in rows), sum(r.total for r in rows)
        data["current_db"] = {"summaries": len(rows), "backed": backed, "total": total,
                              "backed_pct": round(100 * backed / total, 1) if total else None}
        return data

    return app


app = create_app()
