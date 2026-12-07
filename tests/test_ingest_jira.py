import httpx

from shiplog.ingest.jira import JiraRestAPI, JiraSource, adf_to_text, parse_issue

BASE = "https://example.atlassian.net"


def _raw(key="PAY-1", **fields):
    base = {"summary": "Saved cards", "issuetype": {"name": "Story"},
            "status": {"name": "Done", "statusCategory": {"key": "done"}},
            "created": "2026-10-01T09:00:00.000+0000", "resolutiondate": "2026-10-05T17:30:00.000+0200"}
    base.update(fields)
    return {"key": key, "fields": base}


def test_adf_to_text_flattens_nested_paragraphs():
    doc = {"type": "doc", "content": [
        {"type": "paragraph", "content": [{"type": "text", "text": "Hello "}, {"type": "text", "text": "world"}]},
        {"type": "paragraph", "content": [{"type": "text", "text": "Second"}]},
    ]}
    assert adf_to_text(doc) == "Hello world\nSecond\n"
    assert adf_to_text(None) == ""


def test_parse_issue_done_story_with_epic_and_versions():
    item = parse_issue(_raw(parent={"key": "PAY-100", "fields": {"issuetype": {"name": "Epic"}}},
                            fixVersions=[{"name": "Checkout v2"}], assignee={"displayName": "Mei Chen"}),
                       BASE, "payments")
    assert item.state == "closed"
    assert item.kind == "story"
    assert item.epic_key == "PAY-100"
    assert item.fix_versions == ["Checkout v2"]
    assert item.url == f"{BASE}/browse/PAY-1"
    assert item.assignee == "Mei Chen"
    # +0200 offset is converted to UTC
    assert item.closed_at.hour == 15


def test_parse_issue_open_has_no_closed_at():
    item = parse_issue(_raw(status={"name": "In Review", "statusCategory": {"key": "indeterminate"}}), BASE, "payments")
    assert item.state == "open"
    assert item.closed_at is None
    assert item.status == "In Review"


def test_parse_issue_non_epic_parent_is_not_an_epic_link():
    item = parse_issue(_raw(parent={"key": "PAY-9", "fields": {"issuetype": {"name": "Story"}}}), BASE, "payments")
    assert item.epic_key == ""


def test_rest_api_paginates_with_next_page_token():
    pages = {None: {"issues": [{"key": "A-1"}], "nextPageToken": "t2", "isLast": False},
             "t2": {"issues": [{"key": "A-2"}], "isLast": True}}
    seen = []

    def handler(request):
        seen.append(request)
        return httpx.Response(200, json=pages[request.url.params.get("nextPageToken")])

    api = JiraRestAPI(BASE, "me@example.com", "tok", client=httpx.Client(transport=httpx.MockTransport(handler)))
    issues = api.search('project = "A"', ["summary"])
    assert [i["key"] for i in issues] == ["A-1", "A-2"]
    assert seen[0].url.path == "/rest/api/3/search/jql"
    assert seen[0].headers["Authorization"].startswith("Basic ")


class FakeJira:
    base_url = BASE

    def __init__(self):
        self.jql = []

    def search(self, jql, fields):
        self.jql.append(jql)
        return [_raw("PAY-100", summary="Checkout v2", issuetype={"name": "Epic"}, duedate="2026-11-01"),
                _raw("PAY-101")]

    def versions(self, project):
        return [{"id": "1", "name": "Checkout v2", "startDate": "2026-09-01", "releaseDate": "2026-11-02"}]


def test_source_turns_epics_and_versions_into_milestones(team):
    api = FakeJira()
    bundle = JiraSource(api, [team], lookback_days=30).fetch()
    kinds = sorted(m.kind for m in bundle.milestones)
    assert kinds == ["jira_epic", "jira_fix_version"]
    epic = next(m for m in bundle.milestones if m.kind == "jira_epic")
    assert epic.due_date.isoformat() == "2026-11-01"
    assert len(bundle.work_items) == 2
    assert "updated >= -30d" in api.jql[0]
