"""Command line entry point: `python -m shiplog <command>`."""

from __future__ import annotations

import argparse
import json
import sys
from datetime import date
from pathlib import Path

from shiplog import db
from shiplog.config import ROOT, get_settings


def _session(settings):
    engine = db.get_engine(settings.database_url)
    db.init_db(engine)
    return db.session_factory(engine)()


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="shiplog", description="Engineering delivery tracker")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("sync", help="ingest from the configured sources and relink")
    p_sum = sub.add_parser("summarize", help="generate cited weekly summaries")
    p_sum.add_argument("--team")
    p_sum.add_argument("--week", type=date.fromisoformat, help="Monday of the week, YYYY-MM-DD")
    p_sum.add_argument("--judge", action="store_true", help="add the LLM entailment check")
    p_eval = sub.add_parser("eval", help="generate N reports and measure citation backing")
    p_eval.add_argument("--reports", type=int, default=40)
    p_eval.add_argument("--judge", action="store_true")
    p_eval.add_argument("--out", type=Path, default=ROOT / "eval")
    sub.add_parser("demo", help="reset the database, load fixtures and build all summaries")
    p_serve = sub.add_parser("serve", help="run the API server")
    p_serve.add_argument("--host", default="127.0.0.1")
    p_serve.add_argument("--port", type=int, default=8000)
    args = parser.parse_args(argv)
    settings = get_settings()
    judge = getattr(args, "judge", False) or settings.verify_judge

    if args.command == "serve":
        import uvicorn

        uvicorn.run("shiplog.api.app:app", host=args.host, port=args.port)
        return 0

    from shiplog.pipeline import summarize_all, sync
    from shiplog.summarize import make_llm, summarize_week

    session = _session(settings)
    if args.command == "demo":
        db.reset_db(db.get_engine(settings.database_url))
        print(json.dumps(sync(session, settings)))
        rows = summarize_all(session, settings)
        print(f"{len(rows)} summaries, {sum(r.backed for r in rows)}/{sum(r.total for r in rows)} sentences backed")
    elif args.command == "sync":
        print(json.dumps(sync(session, settings)))
    elif args.command == "summarize":
        if args.team and args.week:
            row = summarize_week(session, make_llm(settings), args.team, args.week, judge)
            for s in row.sentences:
                keys = ", ".join(c["key"] for c in s["citations"])
                print(f"- {s['text']} [{keys}] ({s['verification']['status']})")
        else:
            rows = summarize_all(session, settings, use_judge=judge)
            print(f"{len(rows)} summaries, {sum(r.backed for r in rows)}/{sum(r.total for r in rows)} sentences backed")
    elif args.command == "eval":
        from shiplog.evaluation.run import run_evaluation, write_results

        result = run_evaluation(session, settings, reports=args.reports, use_judge=judge,
                                labeled_path=ROOT / "eval" / "labeled_sentences.json")
        json_path, md_path = write_results(result, args.out)
        print(f"Backed: {result['backed_sentences']}/{result['sentences']} = {result['backed_share_pct']}% "
              f"({result['llm_mode']}, {result['model']})")
        print(f"Verifier catches {result['verifier_sensitivity']['overall_detection_rate_pct']}% of corrupted sentences")
        print(f"Wrote {json_path} and {md_path}")
    return 0


if __name__ == "__main__":
    sys.exit(main())
