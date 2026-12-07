# ShipLog evaluation

- Generated: 2026-12-07T19:21:02Z
- LLM mode: `mock` (model `mock-extractive-v1`), LLM judge: off
- Reports: 40 (team-weeks), 0 with no activity
- Weeks: 2026-09-28 to 2026-11-30

## Citation backing

**155 / 155 sentences backed by a valid source = 100.0%**

| Status | Sentences |
|---|---|
| supported | 155 |

| Team | Backed % |
|---|---|
| growth | 100.0 |
| mobile | 100.0 |
| payments | 100.0 |
| platform | 100.0 |

Average sentences per report: 3.88. Average prompt size: ~454 tokens (chars/4 estimate).

## Verifier sensitivity (synthetic corruptions of backed sentences)

| Corruption | Applied | Caught | Detection % |
|---|---|---|---|
| drop_citations | 155 | 155 | 100.0 |
| foreign_citation | 155 | 155 | 100.0 |
| swap_title | 155 | 155 | 100.0 |
| fabricated_metric | 155 | 155 | 100.0 |
| wrong_person | 128 | 128 | 100.0 |
| wrong_action | 70 | 70 | 100.0 |
| overcount | 55 | 55 | 100.0 |

Overall detection: 100.0%

## Verifier vs. hand labels (LLM-style paraphrases and subtle errors)

44 hand-written sentences (25 supported, 19 unsupported), labeled by meaning before scoring.

- Unsupported sentences caught: 89.5%
- Supported sentences wrongly flagged: 0.0%
- Precision of a 'backed' verdict: 92.6%
- Accuracy: 95.5%

Verifier mistakes:

- [unsupported → supported] The team completed the Observability Revamp milestone. (overclaim: one bug closed, milestone still open)
- [unsupported → supported] Offline Mode is now complete. (overclaim)

> Note: this run used the offline mock summarizer, which only writes extractive, templated
> sentences. Its backing rate measures the pipeline plumbing, not a language model. Run with
> `SHIPLOG_LLM=anthropic` to measure Claude Haiku.
