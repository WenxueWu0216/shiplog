"""Optional second pass: ask the model whether each rule-approved sentence is entailed by its sources.

Off by default (SHIPLOG_VERIFY_JUDGE=1 turns it on). It only ever demotes a
sentence, never promotes one that failed the deterministic rules, and all
sentences of a report go in a single cached call to keep cost down.
"""

from __future__ import annotations

import json
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from shiplog.summarize.llm import LLMClient
from shiplog.verify.verifier import SentenceCheck

JUDGE_SCHEMA = {
    "type": "object",
    "properties": {
        "verdicts": {
            "type": "array",
            "items": {
                "type": "object",
                "properties": {"supported": {"type": "boolean"}, "reason": {"type": "string"}},
                "required": ["supported", "reason"],
                "additionalProperties": False,
            },
        }
    },
    "required": ["verdicts"],
    "additionalProperties": False,
}

JUDGE_SYSTEM = (
    "You check engineering status reports for accuracy. For each sentence, decide whether every claim in it is "
    "directly stated by the source events it cites. Paraphrase is fine; added facts, numbers, impact or people "
    "are not. Return one verdict per sentence, in order."
)


def judge(llm: "LLMClient", sentences: list[dict], events, checks: list[SentenceCheck]) -> list[SentenceCheck]:
    candidates = [i for i, c in enumerate(checks) if c.backed]
    if not candidates:
        return checks
    by_key = {e.key: e for e in events}
    lines = ["Sources:"]
    used = sorted({k for i in candidates for k in sentences[i]["sources"]})
    lines += [by_key[k].render() for k in used]
    lines.append("")
    lines.append("Sentences:")
    for n, i in enumerate(candidates, 1):
        lines.append(f"S{n}: {sentences[i]['text']} [cites: {', '.join(sentences[i]['sources'])}]")
    response = llm.complete(JUDGE_SYSTEM, "\n".join(lines), JUDGE_SCHEMA, max_tokens=1500)
    verdicts = json.loads(response.text).get("verdicts", [])
    out = list(checks)
    for n, i in enumerate(candidates):
        verdict = verdicts[n] if n < len(verdicts) else {"supported": False, "reason": "no verdict returned"}
        if not verdict.get("supported"):
            out[i] = SentenceCheck("unsupported", [f"judge: {verdict.get('reason', '')}".strip()],
                                   checks[i].valid_sources)
    return out
