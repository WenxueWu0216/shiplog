from datetime import date, datetime

from shiplog.linking import link
from shiplog.linking.progress import milestone_progress, week_range, weekly_throughput
from shiplog.linking.refs import closing_refs, commit_pr_number, jira_keys, mentioned_refs, normalize_title
from shiplog.schemas import Commit, IngestBundle, MilestoneSource, PullRequest, TeamConfig, WorkItem


def test_closing_refs_variants():
    text = "Fixes #12, closes acme/web#3 and resolved: #12. Also see #99."
    assert closing_refs(text, "acme/api") == [("acme/api", 12), ("acme/web", 3)]


def test_mentioned_refs_ignore_urls_and_anchors():
    assert mentioned_refs("Refs #4 and acme/x#5", "acme/api") == [("acme/api", 4), ("acme/x", 5)]
    assert mentioned_refs("see https://example.com/page#7", "acme/api") == []


def test_jira_keys_in_lowercase_branch_and_project_filter():
    assert jira_keys("feature/pay-123-saved-cards", {"PAY"}) == ["PAY-123"]
    assert jira_keys("UTF-8 and PAY-7 and PAY-7", {"PAY"}) == ["PAY-7"]
    assert jira_keys("UTF-8 encoding") == ["UTF-8"]  # unfiltered matches anything key-shaped


def test_commit_pr_number_squash_and_merge():
    assert commit_pr_number("Add refunds (#42)") == (42, "squash_commit")
    assert commit_pr_number("Merge pull request #7 from acme/feature\n\nTitle") == (7, "merge_commit")
    assert commit_pr_number("Mention (#42) in the middle of text") is None
    assert commit_pr_number("plain message") is None


def test_normalize_title_merges_spelling_variants():
    assert normalize_title("Checkout V2") == normalize_title("checkout v2") == "checkout-v2"


def _team():
    return TeamConfig(key="pay", name="Payments", github_repos=["acme/api"], jira_projects=["PAY"])


def _bundle(**kw):
    b = IngestBundle(teams=[_team()])
    b.milestones = kw.get("milestones", [
        MilestoneSource("github_milestone", "Checkout V2", "pay", "acme/api:1", due_date=date(2026, 11, 1)),
        MilestoneSource("jira_epic", "Checkout v2", "pay", "PAY-100", start_date=date(2026, 9, 1)),
        MilestoneSource("jira_fix_version", "Refunds", "pay", "PAY:1"),
    ])
    b.work_items = kw.get("items", [])
    b.pull_requests = kw.get("prs", [])
    b.commits = kw.get("commits", [])
    return b


def _item(key, **kw):
    source = "jira" if "-" in key else "github"
    return WorkItem(id=key, key=key, source=source, team_key="pay", project="acme/api" if source == "github" else "PAY",
                    title=kw.pop("title", key), **kw)


def _pr(number, **kw):
    return PullRequest(id=f"acme/api#{number}", key=f"api#{number}", repo="acme/api", number=number, team_key="pay",
                       title=kw.pop("title", "Change"), **kw)


def test_milestones_merge_across_sources():
    result = link(_bundle())
    assert set(result.milestones) == {"pay:checkout-v2", "pay:refunds"}
    ms = result.milestones["pay:checkout-v2"]
    assert ms.title == "Checkout V2"  # GitHub spelling wins
    assert {s["kind"] for s in ms.sources} == {"github_milestone", "jira_epic"}
    assert (ms.start_date, ms.due_date) == (date(2026, 9, 1), date(2026, 11, 1))


def test_issue_milestone_priority_and_evidence():
    items = [
        _item("api#1", gh_milestone="checkout v2"),
        _item("PAY-1", epic_key="PAY-100"),
        _item("PAY-2", fix_versions=["Refunds"]),
        _item("PAY-3"),
    ]
    result = link(_bundle(items=items))
    assert result.item_milestones["api#1"].via == "github_milestone"
    assert result.item_milestones["PAY-1"].via == "jira_epic"
    assert result.item_milestones["PAY-2"].milestone_key == "pay:refunds"
    assert "PAY-3" not in result.item_milestones


def test_pr_links_via_closing_keyword_branch_and_title():
    items = [_item("api#1", gh_milestone="Checkout v2"), _item("PAY-1", epic_key="PAY-100"), _item("PAY-2")]
    prs = [
        _pr(10, body="Closes #1"),
        _pr(11, branch="feature/PAY-1-saved-cards"),
        _pr(12, title="PAY-2: tidy up"),
        _pr(13, title="Bump deps"),
    ]
    result = link(_bundle(items=items, prs=prs))
    by_src = {l.src: l for l in result.links}
    assert (by_src["api#10"].dst, by_src["api#10"].kind) == ("api#1", "closes")
    assert by_src["api#11"].evidence == "jira_key_in_branch"
    assert by_src["api#12"].evidence == "jira_key_in_title"
    assert result.pr_milestones["api#10"].via == "issue api#1"
    assert result.pr_milestones["api#11"].milestone_key == "pay:checkout-v2"
    assert "api#12" not in result.pr_milestones  # PAY-2 has no milestone
    assert "api#13" not in result.pr_milestones


def test_pr_own_milestone_takes_precedence():
    items = [_item("PAY-2", fix_versions=["Refunds"])]
    prs = [_pr(10, title="PAY-2 work", gh_milestone="Checkout v2")]
    result = link(_bundle(items=items, prs=prs))
    assert result.pr_milestones["api#10"] == result.pr_milestones["api#10"].__class__("pay:checkout-v2", "github_milestone")


def test_unknown_references_are_not_linked():
    prs = [_pr(10, body="Fixes #999 and PAY-404")]
    assert link(_bundle(prs=prs)).links == []


def test_commits_link_to_prs_by_message_or_sha():
    items = [_item("PAY-1", epic_key="PAY-100")]
    prs = [_pr(10, branch="PAY-1-x", commit_shas=["sha-rebased"]), _pr(11)]
    commits = [
        Commit(id="c1", key="api@c1", sha="c1", repo="acme/api", team_key="pay", message="Do it (#10)"),
        Commit(id="c2", key="api@c2", sha="sha-rebased", repo="acme/api", team_key="pay", message="Do it"),
        Commit(id="c3", key="api@c3", sha="c3", repo="acme/api", team_key="pay", message="Merge pull request #11 from x"),
        Commit(id="c4", key="api@c4", sha="c4", repo="acme/api", team_key="pay", message="PAY-1 hotfix"),
    ]
    result = link(_bundle(items=items, prs=prs, commits=commits))
    assert result.commit_prs == {"api@c1": "api#10", "api@c2": "api#10", "api@c3": "api#11"}
    assert result.commit_milestones["api@c1"].via == "pr api#10"
    assert result.commit_milestones["api@c4"].via == "issue PAY-1"
    assert "api@c3" not in result.commit_milestones


def test_fixture_linking_coverage(bundle, linked):
    merged = [p for p in bundle.pull_requests if p.state == "merged"]
    linked_share = sum(p.key in linked.pr_milestones for p in merged) / len(merged)
    # Chores and unplanned fixes are intentionally unlinked in the sample data.
    assert 0.6 < linked_share < 0.95
    assert len(linked.milestones) == 12
    assert all(ms.due_date for ms in linked.milestones.values())


def test_milestone_progress_statuses():
    class Row:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    items = [Row(kind="story", state="closed"), Row(kind="bug", state="open"), Row(kind="epic", state="open")]
    prs = [Row(state="merged"), Row(state="open")]
    p = milestone_progress(items, prs, due=date(2026, 10, 1), today=date(2026, 12, 1))
    assert (p["items_total"], p["items_done"], p["percent_complete"]) == (2, 1, 50.0)
    assert (p["prs_merged"], p["prs_open"]) == (1, 1)
    assert p["status"] == "overdue"
    assert milestone_progress([Row(kind="task", state="closed")], [])["status"] == "done"
    assert milestone_progress([], [])["status"] == "not_started"


def test_weekly_throughput_buckets_by_iso_week():
    class Row:
        def __init__(self, **kw):
            self.__dict__.update(kw)

    weeks = week_range(date(2026, 10, 7), date(2026, 10, 14))
    assert weeks == [date(2026, 10, 5), date(2026, 10, 12)]
    rows = weekly_throughput(
        [Row(kind="bug", closed_at=datetime(2026, 10, 6), created_at=datetime(2026, 10, 1))],
        [Row(merged_at=datetime(2026, 10, 13)), Row(merged_at=None)],
        [Row(committed_at=datetime(2026, 10, 11))],
        weeks,
    )
    assert rows[0] == {"week": "2026-10-05", "prs_merged": 0, "issues_closed": 1, "issues_opened": 0, "commits": 1}
    assert rows[1]["prs_merged"] == 1
