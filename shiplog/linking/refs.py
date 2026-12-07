"""Reference extraction: issue keys, closing keywords and PR numbers in free text."""

from __future__ import annotations

import re

_CLOSING = r"(?:close[sd]?|fix(?:e[sd])?|resolve[sd]?)"
CLOSING_GH_RE = re.compile(rf"\b{_CLOSING}\s*:?\s+((?:[\w.-]+/[\w.-]+)?#\d+)", re.IGNORECASE)
GH_MENTION_RE = re.compile(r"(?<![\w/#.:-])((?:[\w.-]+/[\w.-]+)?#(\d+))\b")
JIRA_KEY_RE = re.compile(r"\b([A-Z][A-Z0-9]{1,9}-\d+)\b")
CLOSING_JIRA_RE = re.compile(rf"\b{_CLOSING}\s*:?\s+([A-Z][A-Z0-9]{{1,9}}-\d+)\b", re.IGNORECASE)
SQUASH_RE = re.compile(r"\(#(\d+)\)\s*$")
MERGE_RE = re.compile(r"^Merge pull request #(\d+)\b")


def _split_ref(ref: str, default_repo: str) -> tuple[str, int]:
    repo, _, number = ref.partition("#")
    return (repo or default_repo, int(number))


def closing_refs(text: str, default_repo: str) -> list[tuple[str, int]]:
    """`Closes #12` / `fixes org/repo#3` style references, as (repo, number)."""
    seen: list[tuple[str, int]] = []
    for match in CLOSING_GH_RE.finditer(text or ""):
        ref = _split_ref(match.group(1), default_repo)
        if ref not in seen:
            seen.append(ref)
    return seen


def mentioned_refs(text: str, default_repo: str) -> list[tuple[str, int]]:
    """Any `#12` or `org/repo#12` mention, including closing ones."""
    seen: list[tuple[str, int]] = []
    for match in GH_MENTION_RE.finditer(text or ""):
        ref = _split_ref(match.group(1), default_repo)
        if ref not in seen:
            seen.append(ref)
    return seen


def jira_keys(text: str, projects: set[str] | None = None) -> list[str]:
    """Jira keys such as PAY-123; branch names are matched case-insensitively."""
    keys: list[str] = []
    for match in JIRA_KEY_RE.finditer((text or "").upper()):
        key = match.group(1)
        if projects is not None and key.split("-")[0] not in projects:
            continue
        if key not in keys:
            keys.append(key)
    return keys


def closing_jira_keys(text: str) -> set[str]:
    return {m.group(1).upper() for m in CLOSING_JIRA_RE.finditer(text or "")}


def commit_pr_number(message: str) -> tuple[int, str] | None:
    """PR number from a squash (`Title (#12)`) or merge (`Merge pull request #12`) commit."""
    first_line = (message or "").splitlines()[0] if message else ""
    if m := MERGE_RE.match(first_line):
        return int(m.group(1)), "merge_commit"
    if m := SQUASH_RE.search(first_line):
        return int(m.group(1)), "squash_commit"
    return None


def normalize_title(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", (title or "").lower()).strip("-")
