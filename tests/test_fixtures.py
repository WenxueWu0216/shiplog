from shiplog.ingest.fixtures import FixtureGitHubAPI


def test_fixture_bundle_is_realistic(bundle):
    assert len(bundle.teams) == 4
    assert len(bundle.pull_requests) > 80
    assert {w.source for w in bundle.work_items} == {"github", "jira"}
    states = {p.state for p in bundle.pull_requests}
    assert states == {"merged", "open", "closed"}


def test_fixture_keys_are_unique(bundle):
    keys = [w.key for w in bundle.work_items] + [p.key for p in bundle.pull_requests]
    assert len(keys) == len(set(keys))


def test_fixture_issue_endpoint_contains_prs_that_get_filtered(settings, bundle):
    raw = FixtureGitHubAPI(settings.fixtures_dir).list("/repos/acme-demo/mobile-app/issues")
    assert any("pull_request" in r for r in raw)
    gh_items = {w.key for w in bundle.work_items if w.project == "acme-demo/mobile-app"}
    pr_keys = {p.key for p in bundle.pull_requests if p.repo == "acme-demo/mobile-app"}
    assert not gh_items & pr_keys


def test_fixture_api_rejects_unknown_paths(settings):
    import pytest

    with pytest.raises(ValueError):
        FixtureGitHubAPI(settings.fixtures_dir).list("/user/repos")
