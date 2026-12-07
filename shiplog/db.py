"""SQLAlchemy models and session helpers (PostgreSQL in production, SQLite in tests)."""

from __future__ import annotations

from datetime import date, datetime
from typing import Iterator

from sqlalchemy import (
    JSON,
    Date,
    DateTime,
    ForeignKey,
    Integer,
    String,
    Text,
    UniqueConstraint,
    create_engine,
)
from sqlalchemy.engine import Engine
from sqlalchemy.orm import DeclarativeBase, Mapped, Session, mapped_column, sessionmaker


class Base(DeclarativeBase):
    pass


class Team(Base):
    __tablename__ = "teams"

    key: Mapped[str] = mapped_column(String(64), primary_key=True)
    name: Mapped[str] = mapped_column(String(128))
    github_repos: Mapped[list] = mapped_column(JSON, default=list)
    jira_projects: Mapped[list] = mapped_column(JSON, default=list)
    members: Mapped[dict] = mapped_column(JSON, default=dict)


class Milestone(Base):
    __tablename__ = "milestones"

    key: Mapped[str] = mapped_column(String(128), primary_key=True)
    title: Mapped[str] = mapped_column(String(256))
    team_key: Mapped[str] = mapped_column(ForeignKey("teams.key"), index=True)
    sources: Mapped[list] = mapped_column(JSON, default=list)
    start_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)


class WorkItem(Base):
    __tablename__ = "work_items"

    id: Mapped[str] = mapped_column(String(256), primary_key=True)
    key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    source: Mapped[str] = mapped_column(String(16))
    team_key: Mapped[str] = mapped_column(ForeignKey("teams.key"), index=True)
    project: Mapped[str] = mapped_column(String(128))
    title: Mapped[str] = mapped_column(Text)
    kind: Mapped[str] = mapped_column(String(32), default="issue")
    body: Mapped[str] = mapped_column(Text, default="")
    state: Mapped[str] = mapped_column(String(16), default="open")
    status: Mapped[str] = mapped_column(String(64), default="")
    url: Mapped[str] = mapped_column(Text, default="")
    author: Mapped[str] = mapped_column(String(128), default="")
    assignee: Mapped[str] = mapped_column(String(128), default="")
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    labels: Mapped[list] = mapped_column(JSON, default=list)
    milestone_key: Mapped[str | None] = mapped_column(ForeignKey("milestones.key"), nullable=True, index=True)
    milestone_via: Mapped[str] = mapped_column(String(64), default="")


class PullRequest(Base):
    __tablename__ = "pull_requests"

    id: Mapped[str] = mapped_column(String(256), primary_key=True)
    key: Mapped[str] = mapped_column(String(128), unique=True, index=True)
    repo: Mapped[str] = mapped_column(String(128))
    number: Mapped[int] = mapped_column(Integer)
    team_key: Mapped[str] = mapped_column(ForeignKey("teams.key"), index=True)
    title: Mapped[str] = mapped_column(Text)
    body: Mapped[str] = mapped_column(Text, default="")
    branch: Mapped[str] = mapped_column(String(256), default="")
    state: Mapped[str] = mapped_column(String(16), default="open")
    author: Mapped[str] = mapped_column(String(128), default="")
    url: Mapped[str] = mapped_column(Text, default="")
    created_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    merged_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    closed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    additions: Mapped[int] = mapped_column(Integer, default=0)
    deletions: Mapped[int] = mapped_column(Integer, default=0)
    milestone_key: Mapped[str | None] = mapped_column(ForeignKey("milestones.key"), nullable=True, index=True)
    milestone_via: Mapped[str] = mapped_column(String(64), default="")


class Commit(Base):
    __tablename__ = "commits"

    id: Mapped[str] = mapped_column(String(256), primary_key=True)
    key: Mapped[str] = mapped_column(String(128), index=True)
    sha: Mapped[str] = mapped_column(String(64))
    repo: Mapped[str] = mapped_column(String(128))
    team_key: Mapped[str] = mapped_column(ForeignKey("teams.key"), index=True)
    message: Mapped[str] = mapped_column(Text)
    author: Mapped[str] = mapped_column(String(128), default="")
    url: Mapped[str] = mapped_column(Text, default="")
    committed_at: Mapped[datetime | None] = mapped_column(DateTime, nullable=True)
    pr_key: Mapped[str | None] = mapped_column(String(128), nullable=True)
    milestone_key: Mapped[str | None] = mapped_column(ForeignKey("milestones.key"), nullable=True, index=True)
    milestone_via: Mapped[str] = mapped_column(String(64), default="")


class Link(Base):
    __tablename__ = "links"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    src_key: Mapped[str] = mapped_column(String(128), index=True)
    dst_key: Mapped[str] = mapped_column(String(128), index=True)
    kind: Mapped[str] = mapped_column(String(32))  # closes | references | contains
    evidence: Mapped[str] = mapped_column(String(64))


class Summary(Base):
    __tablename__ = "summaries"
    __table_args__ = (UniqueConstraint("team_key", "week_start"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, autoincrement=True)
    team_key: Mapped[str] = mapped_column(ForeignKey("teams.key"), index=True)
    week_start: Mapped[date] = mapped_column(Date, index=True)
    model: Mapped[str] = mapped_column(String(64))
    created_at: Mapped[datetime] = mapped_column(DateTime)
    sentences: Mapped[list] = mapped_column(JSON, default=list)
    backed: Mapped[int] = mapped_column(Integer, default=0)
    total: Mapped[int] = mapped_column(Integer, default=0)
    event_count: Mapped[int] = mapped_column(Integer, default=0)


_engines: dict[str, Engine] = {}


def get_engine(url: str) -> Engine:
    if url not in _engines:
        kwargs: dict = {"future": True}
        if url.startswith("sqlite"):
            kwargs["connect_args"] = {"check_same_thread": False}
            if ":memory:" in url:
                from sqlalchemy.pool import StaticPool

                kwargs["poolclass"] = StaticPool
        _engines[url] = create_engine(url, **kwargs)
    return _engines[url]


def init_db(engine: Engine) -> None:
    Base.metadata.create_all(engine)


def reset_db(engine: Engine) -> None:
    Base.metadata.drop_all(engine)
    Base.metadata.create_all(engine)


def session_factory(engine: Engine) -> sessionmaker[Session]:
    return sessionmaker(bind=engine, expire_on_commit=False)


def iter_session(factory: sessionmaker[Session]) -> Iterator[Session]:
    session = factory()
    try:
        yield session
    finally:
        session.close()
