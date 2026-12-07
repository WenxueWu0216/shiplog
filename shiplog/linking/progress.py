"""Progress roll-ups for milestones and teams.

These work on any objects with the attributes used below, so they serve both
the ORM rows behind the API and plain dataclasses in tests.
"""

from __future__ import annotations

from collections import defaultdict
from datetime import date, timedelta
from typing import Any, Iterable

from shiplog.timeutil import week_start


def milestone_progress(items: Iterable[Any], prs: Iterable[Any], due: date | None = None,
                       today: date | None = None) -> dict:
    work = [i for i in items if getattr(i, "kind", "") != "epic"]
    prs = list(prs)
    done = sum(1 for i in work if i.state == "closed")
    total = len(work)
    pct = round(100 * done / total, 1) if total else 0.0
    status = "not_started"
    if total and done == total:
        status = "done"
    elif done or any(p.state in {"open", "merged"} for p in prs):
        status = "in_progress"
    if status != "done" and due and today and due < today:
        status = "overdue"
    return {
        "items_total": total,
        "items_done": done,
        "percent_complete": pct,
        "prs_merged": sum(1 for p in prs if p.state == "merged"),
        "prs_open": sum(1 for p in prs if p.state == "open"),
        "status": status,
    }


def weekly_throughput(items: Iterable[Any], prs: Iterable[Any], commits: Iterable[Any],
                      weeks: list[date]) -> list[dict]:
    counts: dict[date, dict[str, int]] = defaultdict(lambda: {"prs_merged": 0, "issues_closed": 0,
                                                              "issues_opened": 0, "commits": 0})
    for p in prs:
        if p.merged_at:
            counts[week_start(p.merged_at)]["prs_merged"] += 1
    for i in items:
        if getattr(i, "kind", "") == "epic":
            continue
        if i.closed_at:
            counts[week_start(i.closed_at)]["issues_closed"] += 1
        if i.created_at:
            counts[week_start(i.created_at)]["issues_opened"] += 1
    for c in commits:
        if c.committed_at:
            counts[week_start(c.committed_at)]["commits"] += 1
    return [{"week": w.isoformat(), **counts[w]} for w in weeks]


def week_range(first: date, last: date) -> list[date]:
    start, end = week_start(first), week_start(last)
    out = []
    while start <= end:
        out.append(start)
        start += timedelta(days=7)
    return out
