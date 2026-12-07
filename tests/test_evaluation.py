import json
from pathlib import Path

from shiplog.evaluation.perturb import PERTURBATIONS
from shiplog.evaluation.run import evaluate_labeled, render_markdown, run_evaluation

ROOT = Path(__file__).resolve().parent.parent


def test_run_evaluation_small(loaded_session, settings):
    result = run_evaluation(loaded_session, settings, reports=8, labeled_path=ROOT / "eval" / "labeled_sentences.json")
    assert result["reports"] == 8
    assert result["sentences"] == sum(result["status_counts"].values())
    assert 0 <= result["backed_share_pct"] <= 100
    assert result["llm_mode"] == "mock"
    assert result["paid_tokens_this_run"]["cost_usd"] == 0
    assert result["labeled_verifier_check"]["sentences"] == 44
    md = render_markdown(result)
    assert "sentences backed by a valid source" in md
    assert "offline mock summarizer" in md


def test_perturbations_change_the_sentence():
    s = {"text": "For Checkout v2, the team merged 2 PRs: “Add a” and “Add b”.", "sources": ["x#1", "x#2"]}

    class E:
        key, title = "y#9", "Rotate keys"

    ctx = {"foreign_events": [E()], "outsiders": ["Kevin Wong"]}
    for name, fn in PERTURBATIONS.items():
        out = fn(s, ctx)
        assert out is not None, name
        assert out != s, name
    assert PERTURBATIONS["overcount"](s, ctx)["text"].count("5 PRs") == 1


def test_labeled_set_is_well_formed():
    rows = json.loads((ROOT / "eval" / "labeled_sentences.json").read_text())
    assert {r["label"] for r in rows} == {"supported", "unsupported"}
    assert all({"team", "week", "text", "sources", "label"} <= r.keys() for r in rows)


def test_evaluate_labeled_reports_confusion(loaded_session, tmp_path):
    path = tmp_path / "labels.json"
    path.write_text(json.dumps([
        {"team": "payments", "week": "2026-10-19", "text": "Priya Raman merged the checkout rollout flag.",
         "sources": ["payments-api#5"], "label": "unsupported"},
        {"team": "payments", "week": "2026-10-19", "text": "No source here.", "sources": [], "label": "supported"},
    ]))
    result = evaluate_labeled(loaded_session, path)
    assert result["unsupported_caught_pct"] == 100.0
    assert result["supported_wrongly_flagged_pct"] == 100.0
    assert len(result["mistakes"]) == 1
