from dataclasses import dataclass, field
from datetime import date

from shiplog.verify import backed_share, verify_sentence, verify_summary


@dataclass
class Ev:
    key: str
    type: str
    action: str
    title: str
    actor: str = ""
    kind: str = ""
    milestone: str = ""
    links: list = field(default_factory=list)
    day: date = date(2026, 10, 14)


EVENTS = {
    "api#45": Ev("api#45", "pr", "merged", "Add idempotency keys to refund retries", "mchen", milestone="Refunds Automation",
                 links=["PAY-88"]),
    "PAY-88": Ev("PAY-88", "issue", "closed", "Refund retries can double-charge customers", "Mei Chen", "bug",
                 "Refunds Automation", ["api#45"]),
    "api#46": Ev("api#46", "pr", "in_review", "Support partial refunds in admin console", "aokafor",
                 milestone="Refunds Automation"),
    "api#47": Ev("api#47", "pr", "merged", "Bump eslint from 9.12 to 9.14", "jkowalski"),
    "api#50": Ev("api#50", "issue", "opened", "Intermittent 502 from health check endpoint", "aokafor", "bug"),
}
PEOPLE = {"mchen": "Mei Chen", "aokafor": "Ada Okafor", "jkowalski": "Jan Kowalski", "kwong": "Kevin Wong"}
MILESTONES = {"Refunds Automation", "Checkout v2"}


def check(text, sources):
    return verify_sentence(text, sources, EVENTS, PEOPLE, MILESTONES)


def test_supported_paraphrase_passes():
    c = check("Mei Chen merged idempotency keys for refund retries, closing the double-charge bug.", ["api#45", "PAY-88"])
    assert c.status == "supported", c.reasons
    assert c.backed


def test_missing_citation():
    assert check("The team had a productive week.", []).status == "no_source"


def test_citation_outside_the_week_is_invalid():
    c = check("Merged idempotency keys for refund retries.", ["api#45", "api#999"])
    assert c.status == "invalid_source"
    assert c.valid_sources == ["api#45"]
    assert "api#999" in c.reasons[0]


def test_action_mismatch_merged_vs_in_review():
    c = check("Partial refunds in the admin console were merged.", ["api#46"])
    assert c.status == "unsupported"
    assert "merged" in c.reasons[0]


def test_in_review_claim_needs_open_pr():
    assert check("Partial refunds in the admin console are in review.", ["api#46"]).backed
    assert not check("Idempotency keys for refund retries are still in review.", ["api#45"]).backed


def test_hyphenated_compounds_are_not_verb_claims():
    c = check("An order-shipped refund retries double-charge bug is in review.", ["api#46", "PAY-88"])
    assert not any("merged" in r for r in c.reasons)


def test_quoted_title_must_match_a_cited_title():
    ok = check("Merged “Add idempotency keys to refund retries”.", ["api#45"])
    bad = check("Merged “Rewrite billing service in Rust”.", ["api#45"])
    assert ok.backed
    assert any("does not match" in r for r in bad.reasons)


def test_uncited_key_in_text_is_flagged_but_linked_key_is_allowed():
    assert check("Merged idempotency keys for refund retries (fixes PAY-88).", ["api#45"]).backed
    c = check("Merged idempotency keys for refund retries, see api#46.", ["api#45"])
    assert any("api#46" in r for r in c.reasons)


def test_person_not_on_cited_items_is_flagged():
    c = check("Kevin Wong merged idempotency keys for refund retries.", ["api#45"])
    assert any("Kevin Wong" in r for r in c.reasons)
    assert check("mchen merged idempotency keys for refund retries.", ["api#45"]).backed


def test_milestone_attribution_must_match():
    assert check("For Refunds Automation, idempotency keys for refund retries were merged.", ["api#45"]).backed
    c = check("For Checkout v2, eslint was bumped.", ["api#47"])
    assert any("Checkout v2" in r for r in c.reasons)


def test_count_claims_cannot_exceed_citations():
    assert check("Merged two PRs: idempotency keys and an eslint bump.", ["api#45", "api#47"]).backed
    c = check("Merged five PRs including idempotency keys for refund retries.", ["api#45"])
    assert any("claims 5" in r for r in c.reasons)


def test_invented_numbers_are_flagged_but_title_numbers_are_fine():
    assert check("A bug was opened for intermittent 502 errors from the health check endpoint.", ["api#50"]).backed
    c = check("Idempotency keys for refund retries were merged, cutting refund errors by 40%.", ["api#45"])
    assert any("40%" in r for r in c.reasons)


def test_unrelated_content_is_flagged():
    c = check("The team migrated the warehouse database to Cassandra clusters.", ["api#47"])
    assert c.status == "unsupported"
    assert any("content not found" in r for r in c.reasons)


def test_verify_summary_and_backed_share():
    sentences = [
        {"text": "Merged idempotency keys for refund retries.", "sources": ["api#45"]},
        {"text": "Overall a great week.", "sources": []},
    ]
    checks = verify_summary(sentences, EVENTS.values(), people=PEOPLE)
    assert [c.status for c in checks] == ["supported", "no_source"]
    assert backed_share(checks) == (1, 2)
    assert checks[0].as_dict()["valid_sources"] == ["api#45"]
