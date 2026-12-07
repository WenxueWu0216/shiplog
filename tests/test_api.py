import pytest
from fastapi.testclient import TestClient

from shiplog.api.app import create_app
from shiplog.pipeline import summarize_all


@pytest.fixture(scope="module")
def client(loaded_session, settings):
    summarize_all(loaded_session, settings)
    with TestClient(create_app(settings)) as c:
        yield c


def test_health(client):
    body = client.get("/api/health").json()
    assert body["status"] == "ok"
    assert body["llm_mode"] == "mock"
    assert body["as_of"] == "2026-12-06"


def test_teams_list_has_progress(client):
    teams = client.get("/api/teams").json()
    assert [t["key"] for t in teams] == ["growth", "mobile", "payments", "platform"]
    pay = next(t for t in teams if t["key"] == "payments")
    assert pay["milestones"] == 3
    assert 0 < pay["progress"]["percent_complete"] < 100
    assert 0 < pay["prs_linked_pct"] <= 100
    assert pay["backed_pct"] is not None


def test_team_detail_and_404(client):
    body = client.get("/api/teams/platform").json()
    assert [m["title"] for m in body["milestone_list"]][0] == "Kubernetes 1.31 Upgrade"
    assert client.get("/api/teams/nope").status_code == 404


def test_milestones_filter_and_status(client):
    all_ms = client.get("/api/milestones").json()
    assert len(all_ms) == 12
    mobile = client.get("/api/milestones", params={"team": "mobile"}).json()
    assert {m["team_key"] for m in mobile} == {"mobile"}
    statuses = {m["progress"]["status"] for m in all_ms}
    assert "done" in statuses and ("in_progress" in statuses or "overdue" in statuses)
    assert client.get("/api/milestones", params={"team": "nope"}).status_code == 404


def test_milestone_detail_explains_links(client):
    body = client.get("/api/milestones/payments:checkout-v2").json()
    assert body["title"] == "Checkout v2"
    assert body["items"] and body["pull_requests"]
    vias = {p["via"] for p in body["pull_requests"]}
    assert any(v.startswith("issue ") for v in vias)
    assert {s["kind"] for s in body["sources"]} >= {"github_milestone", "jira_epic"}
    assert client.get("/api/milestones/missing").status_code == 404


def test_weeks_and_throughput(client):
    weeks = client.get("/api/weeks").json()
    assert len(weeks) == 10 and weeks[0] == "2026-09-28"
    rows = client.get("/api/throughput", params={"team": "growth"}).json()
    assert len(rows) == 10
    assert sum(r["prs_merged"] for r in rows) > 0
    assert set(rows[0]) == {"week", "prs_merged", "issues_closed", "issues_opened", "commits"}


def test_summaries_filter_and_citations(client):
    rows = client.get("/api/summaries", params={"team": "payments", "week": "2026-10-19"}).json()
    assert len(rows) == 1
    s = rows[0]
    assert s["total"] == len(s["sentences"]) > 0
    cite = s["sentences"][0]["citations"][0]
    assert cite["url"].startswith("https://") and cite["key"]
    assert len(client.get("/api/summaries").json()) == 40


def test_generate_summary_endpoint(client):
    resp = client.post("/api/summaries/generate", json={"team": "mobile", "week": "2026-10-26"})
    assert resp.status_code == 200
    assert resp.json()["team_key"] == "mobile"
    assert client.post("/api/summaries/generate", json={"team": "mobile", "week": "2026-10-27"}).status_code == 422
    assert client.post("/api/summaries/generate", json={"team": "x", "week": "2026-10-26"}).status_code == 404


def test_eval_endpoint_reports_current_db(client):
    resp = client.get("/api/eval")
    if resp.status_code == 404:
        pytest.skip("no committed eval results")
    body = resp.json()
    assert body["reports"] == 40
    assert body["current_db"]["total"] > 0
