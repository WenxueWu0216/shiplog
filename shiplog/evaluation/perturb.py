"""Controlled corruptions of backed sentences, used to measure whether the verifier catches bad claims."""

from __future__ import annotations

import re
from typing import Callable

from shiplog.verify.verifier import COUNT_CLAIM, QUOTE

Perturbation = Callable[[dict, dict], dict | None]


def drop_citations(s: dict, ctx: dict) -> dict | None:
    return {"text": s["text"], "sources": []}


def foreign_citation(s: dict, ctx: dict) -> dict | None:
    foreign = ctx.get("foreign_events") or []
    if not foreign:
        return None
    return {"text": s["text"], "sources": [foreign[0].key]}


def swap_title(s: dict, ctx: dict) -> dict | None:
    match = QUOTE.search(s["text"])
    foreign = ctx.get("foreign_events") or []
    if not match or not foreign:
        return None
    text = s["text"][: match.start(1)] + foreign[0].title + s["text"][match.end(1):]
    return {"text": text, "sources": s["sources"]}


def fabricated_metric(s: dict, ctx: dict) -> dict | None:
    return {"text": s["text"].rstrip(". ") + ", cutting p95 latency by 37%.", "sources": s["sources"]}


def wrong_person(s: dict, ctx: dict) -> dict | None:
    outsiders = ctx.get("outsiders") or []
    if not outsiders:
        return None
    text = s["text"]
    return {"text": f"According to {outsiders[0]}, {text[0].lower()}{text[1:]}", "sources": s["sources"]}


def wrong_action(s: dict, ctx: dict) -> dict | None:
    if not re.search(r"\bmerged\b", s["text"]):
        return None
    return {"text": re.sub(r"\bmerged\b", "opened", s["text"], count=1), "sources": s["sources"]}


def overcount(s: dict, ctx: dict) -> dict | None:
    match = COUNT_CLAIM.search(s["text"])
    if not match or not match.group(1).isdigit():
        return None
    inflated = str(int(match.group(1)) + 3)
    return {"text": s["text"][: match.start(1)] + inflated + s["text"][match.end(1):], "sources": s["sources"]}


PERTURBATIONS: dict[str, Perturbation] = {
    "drop_citations": drop_citations,
    "foreign_citation": foreign_citation,
    "swap_title": swap_title,
    "fabricated_metric": fabricated_metric,
    "wrong_person": wrong_person,
    "wrong_action": wrong_action,
    "overcount": overcount,
}
