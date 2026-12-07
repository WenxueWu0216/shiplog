import json
from datetime import date
from types import SimpleNamespace

import pytest
from sqlalchemy import func, select

from shiplog import db
from shiplog.summarize.events import collect_events, render_prompt
from shiplog.summarize.llm import (
    SUMMARY_SCHEMA,
    AnthropicLLM,
    CachedLLM,
    LLMError,
    LLMResponse,
    MockLLM,
    make_llm,
    parse_event_lines,
)
from shiplog.summarize.summarizer import SYSTEM_PROMPT, parse_sentences, summarize_week

WEEK = date(2026, 10, 19)


def test_collect_events_categorizes_actions(loaded_session):
    events = collect_events(loaded_session, "payments", WEEK)
    actions = {e.key: e.action for e in events}
    assert actions["checkout-web#8"] == "merged"
    assert actions["PAY-128"] == "closed"
    assert actions["payments-api#6"] == "in_review"
    assert actions["checkout-web#6"] == "opened"
    # merged and closed work is listed before open work
    order = [e.action for e in events]
    assert order.index("merged") < order.index("in_review")
    assert all("@" not in link for e in events for link in e.links)


def test_prompt_is_compact_and_parseable(loaded_session):
    events = collect_events(loaded_session, "payments", WEEK)
    prompt = render_prompt("Payments", WEEK, events)
    assert "Week: 2026-10-19 to 2026-10-25" in prompt
    assert len(prompt) < 2500  # no bodies or diffs, just the facts needed
    parsed = parse_event_lines(prompt)
    assert [p["key"] for p in parsed] == [e.key for e in events]
    assert parsed[0]["milestone"].strip() == events[0].milestone


def test_mock_llm_only_cites_given_keys(loaded_session):
    events = collect_events(loaded_session, "platform", date(2026, 11, 9))
    out = json.loads(MockLLM().complete(SYSTEM_PROMPT, render_prompt("Platform", date(2026, 11, 9), events),
                                        SUMMARY_SCHEMA).text)
    keys = {e.key for e in events}
    assert 1 <= len(out["sentences"]) <= 7
    assert all(set(s["sources"]) <= keys and s["sources"] for s in out["sentences"])


def test_mock_llm_is_deterministic():
    prompt = 'Events:\n[a#1] PR merged | 2026-10-01 | x | "Do thing" | milestone: M'
    assert MockLLM().complete("s", prompt, SUMMARY_SCHEMA).text == MockLLM().complete("s", prompt, SUMMARY_SCHEMA).text


class CountingLLM:
    model = "counting"

    def __init__(self):
        self.calls = 0

    def complete(self, system, prompt, schema, max_tokens=2000):
        self.calls += 1
        return LLMResponse(text='{"sentences": []}', model=self.model, input_tokens=100, output_tokens=20)


def test_cache_avoids_repeat_calls(tmp_path):
    inner = CountingLLM()
    llm = CachedLLM(inner, tmp_path)
    first = llm.complete("sys", "prompt", SUMMARY_SCHEMA)
    second = llm.complete("sys", "prompt", SUMMARY_SCHEMA)
    llm.complete("sys", "other prompt", SUMMARY_SCHEMA)
    assert inner.calls == 2
    assert (llm.hits, llm.misses) == (1, 2)
    assert not first.cached and second.cached
    assert llm.tokens == {"input": 200, "output": 40}
    # a fresh process re-uses the files on disk
    assert CachedLLM(CountingLLM(), tmp_path).complete("sys", "prompt", SUMMARY_SCHEMA).cached


def test_cache_key_includes_model(tmp_path):
    a, b = CountingLLM(), CountingLLM()
    b.model = "other-model"
    CachedLLM(a, tmp_path).complete("s", "p", SUMMARY_SCHEMA)
    CachedLLM(b, tmp_path).complete("s", "p", SUMMARY_SCHEMA)
    assert (a.calls, b.calls) == (1, 1)


def _fake_anthropic(stop_reason="end_turn"):
    calls = []

    def create(**kwargs):
        calls.append(kwargs)
        return SimpleNamespace(stop_reason=stop_reason, content=[SimpleNamespace(type="text", text='{"sentences": []}')],
                               usage=SimpleNamespace(input_tokens=321, output_tokens=45))

    return SimpleNamespace(messages=SimpleNamespace(create=create)), calls


def test_anthropic_client_uses_haiku_with_schema_and_low_effort():
    client, calls = _fake_anthropic()
    resp = AnthropicLLM(client=client).complete("system", "prompt", SUMMARY_SCHEMA)
    assert calls[0]["model"] == "claude-haiku-5-5"
    assert calls[0]["system"] == "system"
    assert calls[0]["output_config"]["effort"] == "low"
    assert calls[0]["output_config"]["format"]["schema"] == SUMMARY_SCHEMA
    assert (resp.input_tokens, resp.output_tokens) == (321, 45)


@pytest.mark.parametrize("reason", ["refusal", "max_tokens"])
def test_anthropic_client_raises_on_unusable_stop(reason):
    client, _ = _fake_anthropic(reason)
    with pytest.raises(LLMError):
        AnthropicLLM(client=client).complete("s", "p", SUMMARY_SCHEMA)


def test_make_llm_rejects_unknown_mode(settings):
    from dataclasses import replace

    with pytest.raises(ValueError):
        make_llm(replace(settings, llm_mode="gpt"))
    assert make_llm(settings).model == MockLLM.model


def test_parse_sentences_cleans_and_validates():
    text = '{"sentences": [{"text": " Hi. ", "sources": ["[a#1]", ""]}, {"text": "", "sources": []}, "junk"]}'
    assert parse_sentences(text) == [{"text": "Hi.", "sources": ["a#1"]}]
    with pytest.raises(LLMError):
        parse_sentences("not json")


def test_summarize_week_stores_cited_verified_sentences(loaded_session, settings):
    llm = make_llm(settings)
    row = summarize_week(loaded_session, llm, "payments", WEEK)
    assert row.total == len(row.sentences) > 0
    first = row.sentences[0]
    assert first["citations"][0]["url"].startswith("https://")
    assert first["verification"]["status"] in {"supported", "unsupported", "invalid_source", "no_source"}
    # Re-running replaces the row instead of adding a second one.
    summarize_week(loaded_session, llm, "payments", WEEK)
    count = loaded_session.scalar(select(func.count()).select_from(db.Summary)
                                  .where(db.Summary.team_key == "payments", db.Summary.week_start == WEEK))
    assert count == 1
    assert llm.hits >= 1


def test_empty_week_skips_the_llm(loaded_session):
    inner = CountingLLM()
    row = summarize_week(loaded_session, inner, "payments", date(2025, 1, 6))
    assert inner.calls == 0
    assert row.total == 0 and row.event_count == 0


def _judge_inputs():
    from shiplog.summarize.events import SourceEvent
    from shiplog.verify import verify_summary

    events = [SourceEvent("a#1", "pr", "merged", "Add refund retries", "https://x/1", WEEK, "mchen")]
    sentences = [{"text": "Merged “Add refund retries”.", "sources": ["a#1"]},
                 {"text": "Great week.", "sources": []}]
    return events, sentences, verify_summary(sentences, events)


def test_judge_can_only_demote_rule_approved_sentences():
    from shiplog.verify.judge import judge

    events, sentences, checks = _judge_inputs()

    class Rejecting:
        model = "judge"
        prompts = []

        def complete(self, system, prompt, schema, max_tokens=2000):
            self.prompts.append(prompt)
            return LLMResponse(text='{"verdicts": [{"supported": false, "reason": "adds impact"}]}', model=self.model)

    llm = Rejecting()
    out = judge(llm, sentences, events, checks)
    assert [c.status for c in out] == ["unsupported", "no_source"]
    assert out[0].reasons == ["judge: adds impact"]
    # Only the rule-approved sentence and its cited source go to the judge.
    assert "S1:" in llm.prompts[0] and "S2:" not in llm.prompts[0] and "[a#1]" in llm.prompts[0]


def test_mock_judge_keeps_rule_verdicts():
    from shiplog.verify.judge import judge

    events, sentences, checks = _judge_inputs()
    assert [c.status for c in judge(MockLLM(), sentences, events, checks)] == ["supported", "no_source"]
