"""Check every summary sentence against the events it cites.

A sentence counts as *backed* only if it cites at least one event, every
citation points to an event from that team's week, and nothing in the
sentence contradicts or goes beyond the cited events:

* action verbs (merged, closed, opened, in review) match the cited events,
* quoted titles match a cited title,
* issue/PR keys, people and milestones named in the text belong to the citations,
* counts ("3 PRs") do not exceed what is cited, and other numbers appear in the sources,
* the remaining content words mostly come from the cited titles and milestones.

The rules are deliberately conservative: a false "backed" is worse than a
false flag, because flagged sentences are shown to a human with the reason.
"""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from typing import Iterable, Protocol


class EventLike(Protocol):
    key: str
    type: str
    action: str
    title: str
    actor: str
    kind: str
    milestone: str
    links: list[str]


def _verbs(words: str) -> re.Pattern:
    # Hyphenated compounds ("order-shipped event") are not verb claims.
    return re.compile(rf"(?<![\w-])({words})(?![\w-])", re.I)


ACTION_CLAIMS: dict[str, tuple[re.Pattern, set[str]]] = {
    "merged": (_verbs("merged|merges|landed|shipped"), {"merged"}),
    "closed": (_verbs("closed|resolved|fixed|completed|finished|wrapped up"), {"closed", "merged", "closed_unmerged"}),
    "opened": (_verbs("opened|reported|filed|raised"), {"opened", "in_review"}),
    "in_review": (_verbs("in review|under review|awaiting review|pending review|still open"), {"in_review"}),
    "abandoned": (_verbs("without merging|abandoned|unmerged"), {"closed_unmerged"}),
}

NUMBER_WORDS = {"one": 1, "two": 2, "three": 3, "four": 4, "five": 5, "six": 6, "seven": 7, "eight": 8,
                "nine": 9, "ten": 10, "a single": 1}
COUNT_CLAIM = re.compile(
    r"\b(\d+|one|two|three|four|five|six|seven|eight|nine|ten)\s+(?:merged\s+|new\s+|open\s+|tracked\s+)?"
    r"(prs?|pull requests?|issues?|bugs?|items?|tickets?|stories|story|tasks?|changes?)\b",
    re.I,
)
PR_NOUNS = {"pr", "prs", "pull request", "pull requests", "change", "changes"}
QUOTE = re.compile(r"[“\"]([^”\"]+)[”\"]")
GH_KEY = re.compile(r"\b[\w.-]+#\d+\b")
JIRA_KEY = re.compile(r"\b[A-Z][A-Z0-9]{1,9}-\d+\b")
NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?%?")
WORD = re.compile(r"[a-z0-9]+")

STOPWORDS = set("""
a an the and or but of for to in on at by with from into onto via as is are was were be been being this that these
those it its their his her they them we our team week weekly also while after before during plus then than both
each other more most some any all which who whom whose what when where how there here so such not no only still
has have had do did done does across within up out over under about per same next last first latest
""".split())
GENERIC = set("""
pr prs pull request requests issue issues item items ticket tickets bug bugs story stories task tasks change changes
work milestone milestones tracked progress update updates related outside part ongoing review merged merge merges
landed shipped closed resolved fixed completed finished wrapped opened reported filed raised created new open
pending awaiting continued continue continues started start added focused focus moved kept saw made
""".split())


def _stem(word: str) -> str:
    for suffix in ("ing", "ed", "es", "s"):
        if len(word) > 4 and word.endswith(suffix):
            return word[: -len(suffix)]
    return word


def _tokens(text: str) -> set[str]:
    return {_stem(w) for w in WORD.findall(text.lower())}


def _title_match(quote: str, title: str) -> bool:
    q, t = quote.lower().strip(" .,"), title.lower()
    if q and (q in t or t in q):
        return True
    qt, tt = _tokens(quote), _tokens(title)
    return bool(qt) and len(qt & tt) / len(qt | tt) >= 0.6


@dataclass
class SentenceCheck:
    status: str  # supported | unsupported | invalid_source | no_source
    reasons: list[str] = field(default_factory=list)
    valid_sources: list[str] = field(default_factory=list)

    @property
    def backed(self) -> bool:
        return self.status == "supported"

    def as_dict(self) -> dict:
        return {"status": self.status, "reasons": self.reasons, "valid_sources": self.valid_sources}


def verify_sentence(text: str, sources: list[str], events_by_key: dict[str, EventLike],
                    people: dict[str, str] | None = None, milestones: set[str] | None = None) -> SentenceCheck:
    people = people or {}
    if not sources:
        return SentenceCheck("no_source", ["sentence has no citation"])

    valid = [k for k in sources if k in events_by_key]
    invalid = [k for k in sources if k not in events_by_key]
    if invalid:
        return SentenceCheck("invalid_source", [f"{k} is not part of this team's activity for the week" for k in invalid],
                             valid)

    cited = [events_by_key[k] for k in valid]
    reasons: list[str] = []
    quotes = QUOTE.findall(text)
    bare = QUOTE.sub(" ", text)

    # Action verbs must match what actually happened to the cited items.
    actions = {e.action for e in cited}
    for claim, (pattern, allowed) in ACTION_CLAIMS.items():
        if pattern.search(bare) and not actions & allowed:
            reasons.append(f"says '{claim}' but cited items were {', '.join(sorted(actions))}")

    titles = [e.title for e in cited]
    for q in quotes:
        if not any(_title_match(q, t) for t in titles):
            reasons.append(f"quoted “{q}” does not match a cited title")

    # Keys named in the text must be cited (or directly linked to a citation).
    allowed_keys = set(valid) | {link for e in cited for link in e.links}
    for key in set(GH_KEY.findall(text)) | set(JIRA_KEY.findall(text)):
        if key not in allowed_keys:
            reasons.append(f"mentions {key} without citing it")

    actors = {e.actor for e in cited} | {people.get(e.actor, "") for e in cited}
    actors |= {login for login, name in people.items() if name in actors}
    for login, name in people.items():
        for label in (login, name):
            if label and re.search(rf"(?<![\w-]){re.escape(label)}(?![\w-])", bare, re.I) and label not in actors:
                reasons.append(f"names {label}, who is not on the cited items")
                break

    cited_milestones = {e.milestone for e in cited if e.milestone}
    for ms in milestones or set():
        if ms and re.search(re.escape(ms), bare, re.I) and ms not in cited_milestones:
            reasons.append(f"attributes work to {ms}, but no cited item belongs to it")

    # Counts and other numbers.
    scrubbed = bare
    for ms in (milestones or set()) | cited_milestones:
        scrubbed = re.sub(re.escape(ms), " ", scrubbed, flags=re.I)
    scrubbed = JIRA_KEY.sub(" ", GH_KEY.sub(" ", scrubbed))
    for number, noun in COUNT_CLAIM.findall(scrubbed):
        n = int(number) if number.isdigit() else NUMBER_WORDS[number.lower()]
        relevant = [e for e in cited if (e.type == "pr") == (noun.lower() in PR_NOUNS)]
        if n > len(relevant):
            reasons.append(f"claims {n} {noun} but cites {len(relevant)}")
    count_spans = COUNT_CLAIM.sub(" ", scrubbed)
    source_text = " ".join(f"{e.title} {e.key} {getattr(e, 'day', '')}" for e in cited)
    for number in NUMBER.findall(count_spans):
        if number.rstrip("%") not in source_text:
            reasons.append(f"number {number} does not appear in the cited sources")

    # Remaining content words should mostly come from the sources.
    vocab = set()
    for e in cited:
        vocab |= _tokens(f"{e.title} {e.milestone} {e.kind}")
    names = {t for label in people.items() for part in label for t in _tokens(part)}
    content = {t for t in _tokens(count_spans) if len(t) > 2 and not t.isdigit()} - STOPWORDS - GENERIC - names
    content = {t for t in content if _stem(t) not in GENERIC}
    if content:
        unknown = sorted(content - vocab)
        if len(content) >= 3 and len(unknown) / len(content) > 0.5:
            reasons.append(f"content not found in cited sources: {', '.join(unknown[:5])}")

    return SentenceCheck("unsupported" if reasons else "supported", reasons, valid)


def verify_summary(sentences: Iterable[dict], events: Iterable[EventLike], people: dict[str, str] | set | None = None,
                   milestones: set[str] | None = None) -> list[SentenceCheck]:
    events = list(events)
    by_key = {e.key: e for e in events}
    if isinstance(people, set):
        people = {p: p for p in people}
    if milestones is None:
        milestones = {e.milestone for e in events if e.milestone}
    return [verify_sentence(s["text"], list(s.get("sources", [])), by_key, people, milestones) for s in sentences]


def backed_share(checks: Iterable[SentenceCheck]) -> tuple[int, int]:
    checks = list(checks)
    return sum(c.backed for c in checks), len(checks)
