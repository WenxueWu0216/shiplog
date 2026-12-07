"""Generate N weekly reports, verify every sentence, and write an honest scorecard.

Headline metric: share of summary sentences that the verifier marks as backed
by a valid source. Everything is computed from the generated reports at run
time; nothing here is a fixed or expected value.
"""

from __future__ import annotations

import json
from collections import Counter, defaultdict
from shiplog.timeutil import utcnow
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from shiplog import db
from shiplog.config import Settings
from shiplog.evaluation.perturb import PERTURBATIONS
from shiplog.pipeline import report_weeks
from shiplog.summarize.events import collect_events, render_prompt
from shiplog.summarize.llm import make_llm
from shiplog.summarize.summarizer import SYSTEM_PROMPT, summarize_week
from shiplog.verify.verifier import verify_summary

# Claude Haiku 5.5 list price, USD per million tokens (prompts under 100K tokens).
PRICE_PER_MTOK = {"input": 0.10, "output": 0.50}


def _pct(num: int, den: int) -> float:
    return round(100 * num / den, 1) if den else 0.0


def run_evaluation(session: Session, settings: Settings, reports: int = 40, use_judge: bool = False,
                   labeled_path: Path | None = None) -> dict:
    llm = make_llm(settings)
    teams = list(session.scalars(select(db.Team).order_by(db.Team.key)))
    weeks = report_weeks(session, count=max(1, -(-reports // max(len(teams), 1))))
    pairs = [(t, w) for w in weeks for t in teams][:reports]
    if len(pairs) < reports:
        raise RuntimeError(f"Only {len(pairs)} team-weeks available, {reports} requested")

    statuses: Counter = Counter()
    per_team: dict[str, list[int]] = defaultdict(lambda: [0, 0])
    flagged_examples: list[dict] = []
    prompt_chars: list[int] = []
    perturb_applied: Counter = Counter()
    perturb_caught: Counter = Counter()
    empty_reports = 0

    for team, week in pairs:
        events = collect_events(session, team.key, week)
        if events:
            prompt_chars.append(len(SYSTEM_PROMPT) + len(render_prompt(team.name, week, events)))
        row = summarize_week(session, llm, team.key, week, use_judge)
        if not row.sentences:
            empty_reports += 1
        for s in row.sentences:
            status = s["verification"]["status"]
            statuses[status] += 1
            per_team[team.key][1] += 1
            if status == "supported":
                per_team[team.key][0] += 1
            elif len(flagged_examples) < 12:
                flagged_examples.append({"team": team.key, "week": week.isoformat(), "text": s["text"],
                                         "sources": [c["key"] for c in s["citations"]],
                                         "status": status, "reasons": s["verification"]["reasons"]})

        # Verifier sensitivity: corrupt each backed sentence and check that it gets flagged.
        foreign = [e for other in teams if other.key != team.key for e in collect_events(session, other.key, week)]
        cited = {k for s in row.sentences for k in (c["key"] for c in s["citations"])}
        outsiders = [name for login, name in (team.members or {}).items()
                     if not any(e.actor in (login, name) for e in events if e.key in cited)]
        ctx = {"foreign_events": foreign, "outsiders": outsiders}
        for s in row.sentences:
            if s["verification"]["status"] != "supported":
                continue
            original = {"text": s["text"], "sources": [c["key"] for c in s["citations"]]}
            for name, perturb in PERTURBATIONS.items():
                corrupted = perturb(original, ctx)
                if corrupted is None:
                    continue
                perturb_applied[name] += 1
                check = verify_summary([corrupted], events, people=dict(team.members or {}))[0]
                if not check.backed:
                    perturb_caught[name] += 1

    total = sum(statuses.values())
    backed = statuses["supported"]
    applied_total = sum(perturb_applied.values())
    caught_total = sum(perturb_caught.values())

    return {
        "generated_at": utcnow().replace(microsecond=0).isoformat() + "Z",
        "llm_mode": settings.llm_mode,
        "model": llm.model,
        "judge": use_judge,
        "reports": len(pairs),
        "reports_without_activity": empty_reports,
        "weeks": [w.isoformat() for w in weeks],
        "sentences": total,
        "backed_sentences": backed,
        "backed_share_pct": _pct(backed, total),
        "status_counts": dict(statuses),
        "per_team_backed_pct": {k: _pct(v[0], v[1]) for k, v in sorted(per_team.items())},
        "avg_sentences_per_report": round(total / len(pairs), 2) if pairs else 0,
        "avg_prompt_tokens_estimate": round(sum(prompt_chars) / len(prompt_chars) / 4) if prompt_chars else 0,
        "llm_calls": {"cache_hits": llm.hits, "cache_misses": llm.misses},
        "paid_tokens_this_run": {**llm.tokens,
                                 "cost_usd": round(llm.tokens["input"] / 1e6 * PRICE_PER_MTOK["input"]
                                                   + llm.tokens["output"] / 1e6 * PRICE_PER_MTOK["output"], 4)},
        "verifier_sensitivity": {
            "applied": dict(perturb_applied),
            "caught": dict(perturb_caught),
            "detection_rate_pct": {k: _pct(perturb_caught[k], perturb_applied[k]) for k in perturb_applied},
            "overall_detection_rate_pct": _pct(caught_total, applied_total),
        },
        "flagged_examples": flagged_examples,
        "labeled_verifier_check": evaluate_labeled(session, labeled_path) if labeled_path and labeled_path.exists() else None,
    }


def evaluate_labeled(session: Session, path: Path) -> dict:
    """Score the verifier against hand-labeled, LLM-style sentences (paraphrases and subtle errors)."""
    from datetime import date

    rows = json.loads(Path(path).read_text())
    teams = {t.key: t for t in session.scalars(select(db.Team))}
    confusion = Counter()
    misses: list[dict] = []
    for r in rows:
        team = teams[r["team"]]
        events = collect_events(session, team.key, date.fromisoformat(r["week"]))
        check = verify_summary([r], events, people=dict(team.members or {}))[0]
        predicted = "supported" if check.backed else "unsupported"
        confusion[(r["label"], predicted)] += 1
        if predicted != r["label"]:
            misses.append({"text": r["text"], "label": r["label"], "predicted": predicted,
                           "note": r.get("note", ""), "reasons": check.reasons})
    good = confusion[("supported", "supported")] + confusion[("supported", "unsupported")]
    bad = confusion[("unsupported", "supported")] + confusion[("unsupported", "unsupported")]
    passed = confusion[("supported", "supported")] + confusion[("unsupported", "supported")]
    return {
        "sentences": len(rows),
        "labeled_supported": good,
        "labeled_unsupported": bad,
        "unsupported_caught_pct": _pct(confusion[("unsupported", "unsupported")], bad),
        "supported_wrongly_flagged_pct": _pct(confusion[("supported", "unsupported")], good),
        "precision_of_backed_pct": _pct(confusion[("supported", "supported")], passed),
        "accuracy_pct": _pct(confusion[("supported", "supported")] + confusion[("unsupported", "unsupported")],
                             len(rows)),
        "mistakes": misses,
    }


def render_markdown(result: dict) -> str:
    sens = result["verifier_sensitivity"]
    lines = [
        "# ShipLog evaluation",
        "",
        f"- Generated: {result['generated_at']}",
        f"- LLM mode: `{result['llm_mode']}` (model `{result['model']}`), LLM judge: {'on' if result['judge'] else 'off'}",
        f"- Reports: {result['reports']} (team-weeks), {result['reports_without_activity']} with no activity",
        f"- Weeks: {result['weeks'][0]} to {result['weeks'][-1]}",
        "",
        "## Citation backing",
        "",
        f"**{result['backed_sentences']} / {result['sentences']} sentences backed by a valid source "
        f"= {result['backed_share_pct']}%**",
        "",
        "| Status | Sentences |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in sorted(result["status_counts"].items())],
        "",
        "| Team | Backed % |",
        "|---|---|",
        *[f"| {k} | {v} |" for k, v in result["per_team_backed_pct"].items()],
        "",
        f"Average sentences per report: {result['avg_sentences_per_report']}. "
        f"Average prompt size: ~{result['avg_prompt_tokens_estimate']} tokens (chars/4 estimate).",
        "",
        "## Verifier sensitivity (synthetic corruptions of backed sentences)",
        "",
        "| Corruption | Applied | Caught | Detection % |",
        "|---|---|---|---|",
        *[f"| {k} | {sens['applied'][k]} | {sens['caught'].get(k, 0)} | {sens['detection_rate_pct'][k]} |"
          for k in sens["applied"]],
        "",
        f"Overall detection: {sens['overall_detection_rate_pct']}%",
        "",
    ]
    lab = result.get("labeled_verifier_check")
    if lab:
        lines += [
            "## Verifier vs. hand labels (LLM-style paraphrases and subtle errors)",
            "",
            f"{lab['sentences']} hand-written sentences ({lab['labeled_supported']} supported, "
            f"{lab['labeled_unsupported']} unsupported), labeled by meaning before scoring.",
            "",
            f"- Unsupported sentences caught: {lab['unsupported_caught_pct']}%",
            f"- Supported sentences wrongly flagged: {lab['supported_wrongly_flagged_pct']}%",
            f"- Precision of a 'backed' verdict: {lab['precision_of_backed_pct']}%",
            f"- Accuracy: {lab['accuracy_pct']}%",
            "",
        ]
        if lab["mistakes"]:
            lines.append("Verifier mistakes:")
            lines.append("")
            for m in lab["mistakes"]:
                why = "; ".join(m["reasons"]) or m["note"]
                lines.append(f"- [{m['label']} → {m['predicted']}] {m['text']} ({why})")
            lines.append("")
    if result["llm_mode"] == "mock":
        lines += [
            "> Note: this run used the offline mock summarizer, which only writes extractive, templated",
            "> sentences. Its backing rate measures the pipeline plumbing, not a language model. Run with",
            "> `SHIPLOG_LLM=anthropic` to measure Claude Haiku.",
            "",
        ]
    if result["flagged_examples"]:
        lines += ["## Flagged sentences (sample)", ""]
        for ex in result["flagged_examples"]:
            lines.append(f"- `{ex['team']}` {ex['week']}: {ex['text']} — **{ex['status']}**: {'; '.join(ex['reasons'])}")
        lines.append("")
    return "\n".join(lines)


def write_results(result: dict, out_dir: Path) -> tuple[Path, Path]:
    out_dir.mkdir(parents=True, exist_ok=True)
    suffix = "" if result["llm_mode"] == "mock" else f"-{result['llm_mode']}"
    json_path = out_dir / f"results{suffix}.json"
    md_path = out_dir / f"REPORT{suffix}.md"
    json_path.write_text(json.dumps(result, indent=2) + "\n")
    md_path.write_text(render_markdown(result))
    return json_path, md_path
