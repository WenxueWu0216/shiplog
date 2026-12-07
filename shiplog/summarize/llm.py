"""LLM clients: Claude Haiku via the Anthropic SDK, a deterministic offline mock, and a disk cache."""

from __future__ import annotations

import hashlib
import json
import re
from dataclasses import dataclass
from pathlib import Path
from typing import Protocol

SUMMARY_SCHEMA = {
    "type": "object",
    "properties": {
        "sentences": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {
                    "text": {"type": "string"},
                    "sources": {"type": "array", "items": {"type": "string"}},
                },
                "required": ["text", "sources"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["sentences"],
    "additionalProperties": False,
}


class LLMError(RuntimeError):
    pass


@dataclass
class LLMResponse:
    text: str
    model: str
    input_tokens: int = 0
    output_tokens: int = 0
    cached: bool = False


class LLMClient(Protocol):
    model: str

    def complete(self, system: str, prompt: str, schema: dict, max_tokens: int = 2000) -> LLMResponse: ...


class AnthropicLLM:
    """Claude via the official SDK, with JSON-schema constrained output and low effort to keep cost down."""

    def __init__(self, model: str = "claude-haiku-5-5", client=None) -> None:
        if client is None:
            import anthropic

            client = anthropic.Anthropic()
        self.client = client
        self.model = model

    def complete(self, system: str, prompt: str, schema: dict, max_tokens: int = 2000) -> LLMResponse:
        response = self.client.messages.create(
            model=self.model,
            max_tokens=max_tokens,
            system=system,
            messages=[{"role": "user", "content": prompt}],
            output_config={"effort": "low", "format": {"type": "json_schema", "schema": schema}},
        )
        if response.stop_reason == "refusal":
            raise LLMError("model declined the request")
        if response.stop_reason == "max_tokens":
            raise LLMError("response truncated at max_tokens")
        text = next((b.text for b in response.content if b.type == "text"), "")
        return LLMResponse(text=text, model=self.model, input_tokens=response.usage.input_tokens,
                           output_tokens=response.usage.output_tokens)


_EVENT_LINE = re.compile(
    r"^\[(?P<key>[^\]]+)\] (?P<label>\S+) (?P<action>\S+) \| (?P<day>[\d-]+) \| (?P<actor>[^|]+) \| "
    r'"(?P<title>.*)"(?: \| milestone: (?P<milestone>[^|]+))?(?: \| links: (?P<links>.+))?$'
)


def parse_event_lines(prompt: str) -> list[dict]:
    return [m.groupdict() for line in prompt.splitlines() if (m := _EVENT_LINE.match(line.strip()))]


def _quote_list(titles: list[str]) -> str:
    quoted = [f"“{t}”" for t in titles]
    return quoted[0] if len(quoted) == 1 else ", ".join(quoted[:-1]) + f" and {quoted[-1]}"


class MockLLM:
    """Deterministic, offline stand-in for the summarizer.

    It reads the same compact event lines the real model receives and writes
    templated, extractive sentences. It costs nothing and keeps tests, CI and
    the demo reproducible; it says nothing about how well a real model does.
    """

    model = "mock-extractive-v1"

    def complete(self, system: str, prompt: str, schema: dict, max_tokens: int = 2000) -> LLMResponse:
        if "supported" in json.dumps(schema):
            return self._judge(prompt)
        events = parse_event_lines(prompt)
        sentences: list[dict] = []

        def add(text: str, evs: list[dict]) -> None:
            sentences.append({"text": text, "sources": [e["key"] for e in evs]})

        by_milestone: dict[str, list[dict]] = {}
        for e in events:
            if e["action"] == "merged":
                by_milestone.setdefault((e["milestone"] or "").strip(), []).append(e)
        for milestone, merged in by_milestone.items():
            chunk = merged[:3]
            titles = _quote_list([e["title"] for e in chunk])
            noun = "one PR" if len(chunk) == 1 else f"{len(chunk)} PRs"
            if milestone:
                add(f"For {milestone}, the team merged {noun}: {titles}.", chunk)
            else:
                add(f"Outside milestone work, the team merged {noun}: {titles}.", chunk)

        closed = [e for e in events if e["action"] == "closed"]
        if closed:
            chunk = closed[:3]
            add(f"Closed {len(chunk)} tracked item{'s' if len(chunk) > 1 else ''}: {_quote_list([e['title'] for e in chunk])}.", chunk)
        bugs = [e for e in events if e["action"] == "opened" and e["label"] == "bug"]
        if bugs:
            add(f"New bug reported: {_quote_list([bugs[0]['title']])}.", bugs[:1])
        review = [e for e in events if e["action"] == "in_review"]
        if review:
            chunk = review[:2]
            add(f"Still in review: {_quote_list([e['title'] for e in chunk])}.", chunk)
        return LLMResponse(text=json.dumps({"sentences": sentences[:7]}), model=self.model)

    def _judge(self, prompt: str) -> LLMResponse:
        # The offline judge cannot read meaning, so it defers to the rule-based verdicts.
        count = len(re.findall(r"^S\d+:", prompt, flags=re.MULTILINE))
        verdicts = [{"supported": True, "reason": "mock judge"} for _ in range(count)]
        return LLMResponse(text=json.dumps({"verdicts": verdicts}), model=self.model)


class CachedLLM:
    """Disk cache keyed by model + prompt + schema so reruns never repeat a paid call."""

    def __init__(self, inner: LLMClient, cache_dir: Path) -> None:
        self.inner = inner
        self.model = inner.model
        self.cache_dir = Path(cache_dir)
        self.hits = 0
        self.misses = 0
        self.tokens = {"input": 0, "output": 0}  # tokens actually paid for in this process

    def _path(self, system: str, prompt: str, schema: dict) -> Path:
        payload = json.dumps({"model": self.model, "system": system, "prompt": prompt, "schema": schema},
                             sort_keys=True)
        digest = hashlib.sha256(payload.encode()).hexdigest()
        return self.cache_dir / digest[:2] / f"{digest}.json"

    def complete(self, system: str, prompt: str, schema: dict, max_tokens: int = 2000) -> LLMResponse:
        path = self._path(system, prompt, schema)
        if path.exists():
            self.hits += 1
            data = json.loads(path.read_text())
            return LLMResponse(**{**data, "cached": True})
        self.misses += 1
        response = self.inner.complete(system, prompt, schema, max_tokens)
        self.tokens["input"] += response.input_tokens
        self.tokens["output"] += response.output_tokens
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps({"text": response.text, "model": response.model,
                                    "input_tokens": response.input_tokens,
                                    "output_tokens": response.output_tokens}))
        return response


def make_llm(settings) -> CachedLLM:
    if settings.llm_mode == "anthropic":
        inner: LLMClient = AnthropicLLM(settings.model)
    elif settings.llm_mode == "mock":
        inner = MockLLM()
    else:
        raise ValueError(f"Unknown SHIPLOG_LLM mode: {settings.llm_mode!r} (use 'mock' or 'anthropic')")
    return CachedLLM(inner, settings.cache_dir)
