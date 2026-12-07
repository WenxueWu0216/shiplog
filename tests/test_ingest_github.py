import httpx

from shiplog.ingest.github import GitHubRestAPI, GitHubSource, parse_commit, parse_issue, parse_pull
from shiplog.timeutil import parse_dt


def test_parse_pull_merged_state_and_keys():
    raw = {"number": 42, "title": "Add refunds", "state": "closed", "merged_at": "2026-10-01T10:00:00Z",
           "closed_at": "2026-10-01T10:00:00Z", "created_at": "2026-09-29T08:00:00Z", "user": {"login": "mchen"},
           "head": {"ref": "feature/PAY-1-refunds"}, "html_url": "https://github.com/acme/payments-api/pull/42",
           "milestone": {"title": "Checkout v2"}}
    pr = parse_pull(raw, "acme/payments-api", "payments")
    assert pr.key == "payments-api#42"
    assert pr.id == "acme/payments-api#42"
    assert pr.state == "merged"
    assert pr.branch == "feature/PAY-1-refunds"
    assert pr.gh_milestone == "Checkout v2"
    assert pr.merged_at == parse_dt("2026-10-01T10:00:00Z")


def test_parse_pull_closed_without_merge_and_open():
    closed = parse_pull({"number": 1, "state": "closed", "merged_at": None, "closed_at": "2026-10-01T00:00:00Z"}, "a/b", "t")
    opened = parse_pull({"number": 2, "state": "open"}, "a/b", "t")
    assert closed.state == "closed"
    assert opened.state == "open"
    assert opened.body == ""


def test_parse_issue_skips_pull_requests():
    raw = {"number": 7, "title": "PR in disguise", "pull_request": {"url": "x"}}
    assert parse_issue(raw, "acme/web", "web") is None


def test_parse_issue_fields():
    raw = {"number": 9, "title": "Tax total stale", "state": "closed", "labels": [{"name": "bug"}],
           "milestone": {"title": "Checkout V2"}, "user": {"login": "a"}, "assignee": {"login": "b"},
           "created_at": "2026-10-01T00:00:00Z", "closed_at": "2026-10-03T00:00:00Z", "body": None}
    item = parse_issue(raw, "acme/payments-api", "payments")
    assert item.key == "payments-api#9"
    assert item.kind == "bug"
    assert item.state == "closed"
    assert item.gh_milestone == "Checkout V2"
    assert (item.author, item.assignee) == ("a", "b")
    assert item.body == ""


def test_parse_commit_falls_back_to_git_author_name():
    raw = {"sha": "abcdef1234567", "author": None,
           "commit": {"message": "Fix thing (#3)", "author": {"name": "Mei", "date": "2026-10-01T00:00:00Z"}}}
    commit = parse_commit(raw, "acme/payments-api", "payments")
    assert commit.key == "payments-api@abcdef1"
    assert commit.author == "Mei"


def test_rest_api_follows_link_pagination_and_sends_token():
    seen = []

    def handler(request: httpx.Request) -> httpx.Response:
        seen.append(request)
        if request.url.params.get("page") == "2":
            return httpx.Response(200, json=[{"n": 3}])
        return httpx.Response(200, json=[{"n": 1}, {"n": 2}],
                              headers={"Link": '<https://api.github.com/repos/a/b/pulls?page=2>; rel="next"'})

    api = GitHubRestAPI("secret-token", client=httpx.Client(transport=httpx.MockTransport(handler)))
    items = api.list("/repos/a/b/pulls", {"state": "all"})
    assert [i["n"] for i in items] == [1, 2, 3]
    assert seen[0].headers["Authorization"] == "Bearer secret-token"
    assert seen[0].url.params["per_page"] == "100"
    assert len(seen) == 2


def test_rest_api_raises_on_http_error():
    api = GitHubRestAPI(client=httpx.Client(transport=httpx.MockTransport(lambda r: httpx.Response(401, json={}))))
    try:
        api.list("/repos/a/b/pulls")
    except httpx.HTTPStatusError as exc:
        assert exc.response.status_code == 401
    else:
        raise AssertionError("expected HTTPStatusError")


class FakeAPI:
    def __init__(self, routes):
        self.routes = routes
        self.calls = []

    def list(self, path, params=None):
        self.calls.append((path, params))
        return self.routes.get(path, [])


def test_source_collects_all_resources_and_pr_commits(team):
    api = FakeAPI({
        "/repos/acme/payments-api/milestones": [{"number": 1, "title": "Checkout v2", "due_on": "2026-11-01T00:00:00Z"}],
        "/repos/acme/payments-api/issues": [{"number": 1, "title": "Bug"}, {"number": 2, "title": "PR", "pull_request": {}}],
        "/repos/acme/payments-api/pulls": [{"number": 2, "title": "Fix", "state": "open", "created_at": "2026-10-01T00:00:00Z"}],
        "/repos/acme/payments-api/pulls/2/commits": [{"sha": "aaa"}, {"sha": "bbb"}],
        "/repos/acme/payments-api/commits": [{"sha": "ccc1234", "commit": {"message": "x", "author": {"date": "2026-10-01T00:00:00Z"}}}],
    })
    bundle = GitHubSource(api, [team]).fetch()
    assert [m.title for m in bundle.milestones] == ["Checkout v2"]
    assert [w.key for w in bundle.work_items] == ["payments-api#1"]
    assert bundle.pull_requests[0].commit_shas == ["aaa", "bbb"]
    assert len(bundle.commits) == 1


def test_source_skips_prs_closed_before_since(team):
    api = FakeAPI({"/repos/acme/payments-api/pulls": [
        {"number": 1, "state": "closed", "merged_at": "2026-01-01T00:00:00Z", "closed_at": "2026-01-01T00:00:00Z"},
        {"number": 2, "state": "closed", "merged_at": "2026-10-01T00:00:00Z", "closed_at": "2026-10-01T00:00:00Z"},
    ]})
    bundle = GitHubSource(api, [team], since=parse_dt("2026-09-01T00:00:00Z"), fetch_pr_commits=False).fetch()
    assert [p.number for p in bundle.pull_requests] == [2]
    issue_call = next(c for c in api.calls if c[0].endswith("/issues"))
    assert issue_call[1]["since"] == "2026-09-01T00:00:00Z"
