"""Generate, verify and store one cited summary per team and week."""

from __future__ import annotations

import json
from datetime import date
from sqlalchemy import select
from sqlalchemy.orm import Session

from shiplog import db
from shiplog.summarize.events import SourceEvent, collect_events, render_prompt
from shiplog.summarize.llm import SUMMARY_SCHEMA, LLMClient, LLMError
from shiplog.timeutil import utcnow
from shiplog.verify import verify_summary
from shiplog.verify.judge import judge

SYSTEM_PROMPT = """You write short weekly progress reports for engineering teams.

You get a list of events (merged or open pull requests, opened or closed issues). Each line starts with a key in square brackets.

Rules:
- Use only facts stated in the events. Do not guess impact, motivation, metrics or people who are not listed.
- Every sentence must list in "sources" the 1-3 event keys that directly support it. Only use keys from the list.
- Describe each event with the verb that matches its action: merged, closed, opened/reported, still in review, closed without merging.
- Put PR or issue titles in double quotes when you mention them.
- Write 3 to 7 sentences, grouping related events by milestone. Mention in-review or newly reported work last.

Return JSON: {"sentences": [{"text": "...", "sources": ["KEY", ...]}]}"""


def parse_sentences(text: str) -> list[dict]:
    try:
        data = json.loads(text)
    except json.JSONDecodeError as exc:
        raise LLMError(f"model returned invalid JSON: {exc}") from exc
    out = []
    for s in data.get("sentences", []) if isinstance(data, dict) else []:
        if isinstance(s, dict) and isinstance(s.get("text"), str) and s["text"].strip():
            sources = [str(k).strip().strip("[]") for k in s.get("sources") or [] if str(k).strip()]
            out.append({"text": s["text"].strip(), "sources": sources})
    return out


def build_summary(llm: LLMClient, team: db.Team, week: date, events: list[SourceEvent],
                  use_judge: bool = False) -> tuple[list[dict], str]:
    """Return (sentences with citations and verification, model name)."""
    if not events:
        return [], llm.model
    response = llm.complete(SYSTEM_PROMPT, render_prompt(team.name, week, events), SUMMARY_SCHEMA)
    raw = parse_sentences(response.text)
    checks = verify_summary(raw, events, people=dict(team.members or {}))
    if use_judge:
        checks = judge(llm, raw, events, checks)
    by_key = {e.key: e for e in events}
    sentences = []
    for s, check in zip(raw, checks):
        sentences.append({
            "text": s["text"],
            "citations": [
                {"key": k, "url": by_key[k].url, "title": by_key[k].title, "type": by_key[k].type,
                 "action": by_key[k].action, "valid": True} if k in by_key else
                {"key": k, "url": "", "title": "", "type": "", "action": "", "valid": False}
                for k in s["sources"]
            ],
            "verification": check.as_dict(),
        })
    return sentences, response.model


def summarize_week(session: Session, llm: LLMClient, team_key: str, week: date,
                   use_judge: bool = False) -> db.Summary:
    team = session.get(db.Team, team_key)
    if team is None:
        raise KeyError(team_key)
    events = collect_events(session, team_key, week)
    sentences, model = build_summary(llm, team, week, events, use_judge)
    row = session.scalar(select(db.Summary).where(db.Summary.team_key == team_key, db.Summary.week_start == week))
    if row is None:
        row = db.Summary(team_key=team_key, week_start=week)
        session.add(row)
    row.model = model
    row.created_at = utcnow()
    row.sentences = sentences
    row.total = len(sentences)
    row.backed = sum(1 for s in sentences if s["verification"]["status"] == "supported")
    row.event_count = len(events)
    session.commit()
    return row
