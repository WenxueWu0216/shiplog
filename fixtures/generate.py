"""Generate the sample dataset used by fixtures mode.

The output mirrors the raw GitHub REST and Jira Cloud REST payload shapes so
that fixtures mode goes through exactly the same parsers as live ingestion.
The generator is seeded, so re-running it produces identical files.

    python fixtures/generate.py
"""

from __future__ import annotations

import json
import random
import re
import shutil
from dataclasses import dataclass, field
from datetime import date, datetime, timedelta
from pathlib import Path

OUT = Path(__file__).resolve().parent / "data"
ORG = "acme-demo"
JIRA_SITE = "https://acme-demo.atlassian.net"
FIRST_WEEK = date(2026, 9, 28)
WEEKS = 10
NOW = datetime(2026, 12, 6, 18, 0)

# (kind, tracker, issue title, PR title)
Item = tuple[str, str, str, str]

TEAMS = [
    {
        "key": "payments",
        "name": "Payments",
        "repos": ["payments-api", "checkout-web"],
        "jira": "PAY",
        "merge_style": "squash",
        "members": {"mchen": "Mei Chen", "priya-r": "Priya Raman", "jkowalski": "Jan Kowalski", "aokafor": "Ada Okafor"},
        "milestones": [
            ("Checkout v2", 0, 6, [
                ("story", "jira", "Single-page checkout layout", "Build single-page checkout layout"),
                ("story", "jira", "Saved cards for returning customers", "Add saved card selection to checkout"),
                ("bug", "github", "Tax total not refreshed after address change", "Fix tax total refresh on address change"),
                ("story", "jira", "Apple Pay button on checkout", "Add Apple Pay button to checkout"),
                ("task", "jira", "Feature flag for checkout v2 rollout", "Add checkout_v2 rollout flag"),
                ("bug", "jira", "Coupon field loses focus on mobile Safari", "Fix coupon input focus on mobile Safari"),
                ("story", "github", "Order summary sidebar", "Add order summary sidebar component"),
            ]),
            ("Refunds Automation", 3, 8, [
                ("story", "jira", "Automatic refunds for failed shipments", "Trigger automatic refunds on failed shipment events"),
                ("bug", "jira", "Refund retries can double-charge customers", "Add idempotency keys to refund retries"),
                ("story", "jira", "Refund status webhook for merchants", "Publish refund.status webhook events"),
                ("task", "github", "Backfill refund reason codes", "Backfill refund reason codes migration"),
                ("story", "jira", "Partial refunds in admin console", "Support partial refunds in admin console"),
                ("task", "jira", "Refund reconciliation report", "Add daily refund reconciliation job"),
            ]),
            ("PCI Audit 2026", 6, 12, [
                ("task", "jira", "Rotate card vault encryption keys", "Automate card vault key rotation"),
                ("task", "jira", "Remove PAN from application logs", "Redact card numbers in request logs"),
                ("task", "github", "Quarterly access review for payment services", "Add access review export script"),
                ("story", "jira", "Network segmentation evidence for auditors", "Export network policy evidence bundle"),
                ("task", "jira", "Tokenize stored billing addresses", "Tokenize billing addresses at rest"),
            ]),
        ],
    },
    {
        "key": "platform",
        "name": "Platform",
        "repos": ["platform-infra", "api-gateway"],
        "jira": "PLAT",
        "merge_style": "merge",
        "members": {"rgarcia": "Rosa Garcia", "tnguyen": "Tuan Nguyen", "bsmith": "Ben Smith", "ylin": "Yuki Lin"},
        "milestones": [
            ("Kubernetes 1.31 Upgrade", 0, 5, [
                ("task", "jira", "Upgrade staging cluster to 1.31", "Bump staging cluster to Kubernetes 1.31"),
                ("task", "jira", "Replace deprecated PodSecurityPolicy manifests", "Migrate manifests to Pod Security Admission"),
                ("bug", "github", "Ingress controller crashloops on 1.31 nodes", "Pin ingress-nginx to 1.31 compatible release"),
                ("task", "jira", "Upgrade production cluster to 1.31", "Roll production node pools to Kubernetes 1.31"),
                ("task", "jira", "Update Helm charts for new API versions", "Update Helm charts to autoscaling/v2"),
            ]),
            ("Observability Revamp", 2, 9, [
                ("story", "jira", "OpenTelemetry tracing for core services", "Add OpenTelemetry tracing to core services"),
                ("story", "jira", "Service-level objective dashboards", "Add SLO dashboards for tier-1 services"),
                ("task", "github", "Drop unused high-cardinality metrics", "Drop high-cardinality http_path label"),
                ("bug", "jira", "Log shipping drops lines under load", "Increase log shipper buffer and add backpressure"),
                ("story", "jira", "Alert routing by service ownership", "Route alerts by CODEOWNERS service ownership"),
                ("task", "jira", "Tracing sampling policy", "Add tail-based sampling policy for traces"),
            ]),
            ("Gateway Rate Limiting", 6, 12, [
                ("story", "jira", "Per-tenant rate limits in API gateway", "Add per-tenant token bucket rate limiter"),
                ("story", "github", "Rate limit headers on responses", "Return RateLimit-* headers from gateway"),
                ("task", "jira", "Redis cluster for rate limit counters", "Provision Redis cluster for rate limit state"),
                ("bug", "jira", "Burst traffic bypasses limiter during deploys", "Share limiter state across gateway replicas"),
                ("task", "jira", "Load test the rate limiter", "Add k6 load test for rate limiter"),
            ]),
        ],
    },
    {
        "key": "mobile",
        "name": "Mobile",
        "repos": ["mobile-app"],
        "jira": "MOB",
        "merge_style": "rebase",
        "members": {"dpatel": "Dev Patel", "lmartin": "Lucie Martin", "sokoro": "Sam Okoro", "hkim": "Hana Kim"},
        "milestones": [
            ("Offline Mode", 0, 7, [
                ("story", "github", "Cache order history for offline viewing", "Cache order history in local SQLite store"),
                ("story", "github", "Queue cart changes while offline", "Queue cart mutations while offline"),
                ("bug", "github", "Offline banner flickers on reconnect", "Debounce offline banner on reconnect"),
                ("story", "jira", "Sync conflict resolution for cart", "Resolve cart sync conflicts with server-wins policy"),
                ("task", "github", "Offline mode analytics events", "Track offline mode analytics events"),
                ("bug", "jira", "Images missing in offline order details", "Prefetch order thumbnails for offline use"),
            ]),
            ("iOS 19 Support", 3, 7, [
                ("task", "github", "Build with Xcode 18 and iOS 19 SDK", "Build with iOS 19 SDK"),
                ("bug", "github", "Keyboard covers checkout button on iOS 19", "Fix keyboard inset on checkout screen"),
                ("task", "jira", "Adopt new notification permission prompt", "Adopt iOS 19 notification permission flow"),
                ("bug", "github", "Crash on launch with Dynamic Type XXL", "Fix launch crash with largest Dynamic Type"),
            ]),
            ("Push Notifications v2", 6, 12, [
                ("story", "jira", "Rich push notifications with images", "Add rich push notification service extension"),
                ("story", "github", "Notification preferences screen", "Add notification preferences screen"),
                ("task", "jira", "Migrate push sending to FCM HTTP v1", "Migrate push sender to FCM HTTP v1"),
                ("story", "github", "Deep links from notifications", "Open deep links from notification taps"),
                ("bug", "github", "Duplicate push for order shipped event", "Deduplicate order shipped push events"),
            ]),
        ],
    },
    {
        "key": "growth",
        "name": "Growth",
        "repos": ["growth-web"],
        "jira": "GRW",
        "merge_style": "squash",
        "members": {"egarcia": "Elena Garcia", "kwong": "Kevin Wong", "nadeyemi": "Nia Adeyemi", "oberg": "Olaf Berg"},
        "milestones": [
            ("Onboarding Redesign", 0, 5, [
                ("story", "jira", "Three-step onboarding wizard", "Build three-step onboarding wizard"),
                ("story", "github", "Workspace templates during signup", "Offer workspace templates during signup"),
                ("bug", "github", "Signup form rejects plus-addressed emails", "Accept plus-addressed emails in signup"),
                ("task", "jira", "Onboarding funnel tracking", "Add onboarding funnel analytics events"),
                ("story", "jira", "Invite teammates step", "Add invite teammates step to onboarding"),
            ]),
            ("Referral Program", 2, 8, [
                ("story", "jira", "Referral links with attribution", "Generate referral links with attribution cookie"),
                ("story", "jira", "Referral rewards ledger", "Add referral rewards ledger"),
                ("bug", "github", "Referral credit applied twice on upgrade", "Prevent double referral credit on upgrade"),
                ("story", "github", "Referral dashboard for users", "Add referral dashboard page"),
                ("task", "jira", "Fraud checks for referral signups", "Flag referral signups from disposable domains"),
            ]),
            ("Pricing Page Experiments", 5, 11, [
                ("story", "jira", "Annual billing toggle experiment", "Add annual billing toggle experiment"),
                ("story", "github", "Plan comparison table", "Build plan comparison table"),
                ("task", "jira", "Experiment assignment service integration", "Integrate experiment assignment SDK"),
                ("bug", "github", "Prices flash in wrong currency on load", "Render localized prices server-side"),
                ("story", "jira", "Enterprise contact form on pricing page", "Add enterprise contact form"),
            ]),
        ],
    },
]

CHORES = [
    "Bump eslint from 9.12 to 9.14",
    "Update CI cache key",
    "Upgrade pytest to 8.4",
    "Refresh CODEOWNERS",
    "Bump actions/checkout to v5",
    "Remove dead feature flags",
    "Speed up unit test job",
    "Update README setup steps",
]

UNPLANNED_BUGS = [
    "Intermittent 502 from health check endpoint",
    "Flaky integration test for webhooks",
    "Timezone shown as UTC in email receipts",
    "Dark mode contrast issue in settings",
    "Slow query on audit log page",
    "Search results ignore archived filter",
]


def slug(text: str) -> str:
    return re.sub(r"[^a-z0-9]+", "-", text.lower()).strip("-")[:40]


def iso(dt: datetime | None) -> str | None:
    return dt.strftime("%Y-%m-%dT%H:%M:%SZ") if dt else None


def jira_ts(dt: datetime | None) -> str | None:
    return dt.strftime("%Y-%m-%dT%H:%M:%S.000+0000") if dt else None


def adf(text: str) -> dict:
    return {"type": "doc", "version": 1, "content": [{"type": "paragraph", "content": [{"type": "text", "text": text}]}]}


@dataclass
class RepoState:
    full_name: str
    next_number: int = 1
    issues: list = field(default_factory=list)
    pulls: list = field(default_factory=list)
    commits: list = field(default_factory=list)
    pr_commits: dict = field(default_factory=dict)
    milestones: list = field(default_factory=list)

    def number(self) -> int:
        n = self.next_number
        self.next_number += 1
        return n


class Generator:
    def __init__(self, seed: int = 7) -> None:
        self.rng = random.Random(seed)
        self.sha_counter = 0

    def sha(self) -> str:
        self.sha_counter += 1
        return f"{self.rng.getrandbits(160):040x}"

    def at(self, day: date, hour_lo: int = 9, hour_hi: int = 18) -> datetime:
        return datetime(day.year, day.month, day.day, self.rng.randint(hour_lo, hour_hi), self.rng.randint(0, 59))

    def workday(self, start: date, span_days: int) -> date:
        for _ in range(20):
            d = start + timedelta(days=self.rng.randint(0, max(span_days - 1, 0)))
            if d.weekday() < 5:
                return d
        return start

    def generate(self) -> None:
        if OUT.exists():
            shutil.rmtree(OUT)
        teams_json = []
        for team in TEAMS:
            teams_json.append({
                "key": team["key"],
                "name": team["name"],
                "github_repos": [f"{ORG}/{r}" for r in team["repos"]],
                "jira_projects": [team["jira"]],
                "members": team["members"],
            })
            self.generate_team(team)
        (OUT.parent / "teams.json").write_text(json.dumps({"teams": teams_json}, indent=2) + "\n")

    def generate_team(self, team: dict) -> None:
        rng = self.rng
        logins = list(team["members"].keys())
        repos = {r: RepoState(f"{ORG}/{r}") for r in team["repos"]}
        project = team["jira"]
        jira_issues: list[dict] = []
        versions: list[dict] = []
        jira_next = [100 + rng.randint(0, 40)]

        def jira_key() -> str:
            jira_next[0] += 1
            return f"{project}-{jira_next[0]}"

        def person(login: str) -> dict:
            return {"accountId": f"acc-{login}", "displayName": team["members"][login]}

        for m_index, (title, start_week, end_week, items) in enumerate(team["milestones"]):
            m_start = FIRST_WEEK + timedelta(weeks=start_week)
            m_due = FIRST_WEEK + timedelta(weeks=end_week) - timedelta(days=3)
            # Small spelling differences between systems exercise milestone normalization.
            gh_title = title if m_index % 2 == 0 else title.replace(" v", " V")
            for repo in repos.values():
                repo.milestones.append({
                    "number": m_index + 1,
                    "title": gh_title,
                    "state": "closed" if m_due < NOW.date() else "open",
                    "html_url": f"https://github.com/{repo.full_name}/milestone/{m_index + 1}",
                    "created_at": iso(self.at(m_start - timedelta(days=7))),
                    "due_on": iso(datetime(m_due.year, m_due.month, m_due.day, 7, 0)),
                    "description": f"Tracking milestone for {title}",
                })
            epic_key = jira_key()
            jira_issues.append({
                "key": epic_key,
                "self": f"{JIRA_SITE}/rest/api/3/issue/{epic_key}",
                "fields": {
                    "summary": title.lower().capitalize() if m_index == 1 else title,
                    "issuetype": {"name": "Epic"},
                    "status": {"name": "Done" if m_due < NOW.date() else "In Progress",
                               "statusCategory": {"key": "done" if m_due < NOW.date() else "indeterminate"}},
                    "created": jira_ts(self.at(m_start - timedelta(days=10))),
                    "resolutiondate": jira_ts(datetime(m_due.year, m_due.month, m_due.day, 17)) if m_due < NOW.date() else None,
                    "assignee": person(logins[m_index % len(logins)]),
                    "labels": ["roadmap"],
                    "fixVersions": [],
                    "description": adf(f"Epic for {title}."),
                    "priority": {"name": "High"},
                    "duedate": m_due.isoformat(),
                },
            })
            use_version = m_index != 1
            if use_version:
                versions.append({
                    "id": str(10000 + len(versions) + 1),
                    "name": title,
                    "startDate": m_start.isoformat(),
                    "releaseDate": m_due.isoformat(),
                    "released": m_due < NOW.date(),
                })

            span_days = (m_due - m_start).days
            for i, (kind, tracker, issue_title, pr_title) in enumerate(items):
                frac = (i + 0.5 + rng.uniform(-0.3, 0.3)) / len(items)
                done_day = m_start + timedelta(days=int(span_days * frac))
                while done_day.weekday() >= 5:
                    done_day += timedelta(days=1)
                done_at = self.at(done_day, 11, 18)
                created_at = self.at(done_day - timedelta(days=rng.randint(6, 16)))
                if created_at > NOW:
                    created_at = NOW - timedelta(days=rng.randint(2, 12), hours=rng.randint(0, 8))
                owner = rng.choice(logins)
                repo_name = rng.choice(team["repos"]) if len(team["repos"]) > 1 else team["repos"][0]
                repo = repos[repo_name]
                closed = done_at <= NOW
                in_review = not closed and done_at <= NOW + timedelta(days=9)

                if tracker == "jira":
                    key = jira_key()
                    epic_link = rng.random() < 0.8 or not use_version
                    fields = {
                        "summary": issue_title,
                        "issuetype": {"name": kind.capitalize()},
                        "status": {
                            "name": "Done" if closed else ("In Review" if in_review else rng.choice(["To Do", "In Progress"])),
                            "statusCategory": {"key": "done" if closed else ("indeterminate" if in_review else "new")},
                        },
                        "created": jira_ts(created_at),
                        "resolutiondate": jira_ts(done_at) if closed else None,
                        "assignee": person(owner),
                        "labels": [kind] if kind == "bug" else [],
                        "fixVersions": [{"name": title}] if use_version and (not epic_link or rng.random() < 0.5) else [],
                        "description": adf(f"{issue_title}. Part of {title}."),
                        "priority": {"name": "High" if kind == "bug" else rng.choice(["Medium", "Medium", "Low"])},
                    }
                    if epic_link:
                        fields["parent"] = {"key": epic_key, "fields": {"summary": title, "issuetype": {"name": "Epic"}}}
                    jira_issues.append({"key": key, "self": f"{JIRA_SITE}/rest/api/3/issue/{key}", "fields": fields})
                    ref_style = rng.choice(["title", "branch", "branch", "body"])
                    pr_title_final = f"{key}: {pr_title}" if ref_style == "title" else pr_title
                    branch = f"feature/{key}-{slug(pr_title)}" if ref_style == "branch" else f"{owner}/{slug(pr_title)}"
                    body = f"Implements {key}.\n\nPart of {title}." if ref_style == "body" else f"{pr_title}.\n\nTesting: unit + staging."
                    pr_milestone = None
                else:
                    number = repo.number()
                    milestone_obj = {"number": m_index + 1, "title": gh_title} if rng.random() < 0.9 else None
                    repo.issues.append({
                        "number": number,
                        "title": issue_title,
                        "body": f"{issue_title}.\n\nPart of {title}.",
                        "state": "closed" if closed else "open",
                        "html_url": f"https://github.com/{repo.full_name}/issues/{number}",
                        "user": {"login": rng.choice(logins)},
                        "assignee": {"login": owner},
                        "labels": [{"name": kind}],
                        "milestone": milestone_obj,
                        "created_at": iso(created_at),
                        "closed_at": iso(done_at) if closed else None,
                    })
                    keyword = rng.choice(["Closes", "Fixes", "Resolves"])
                    ref = f"#{number}" if rng.random() < 0.75 else f"{repo.full_name}#{number}"
                    pr_title_final = pr_title
                    branch = f"{owner}/{slug(pr_title)}"
                    body = f"{pr_title}.\n\n{keyword} {ref}"
                    # Without a milestone on the issue, put it on the PR so linking can still find it.
                    pr_milestone = None if milestone_obj else {"number": m_index + 1, "title": gh_title}

                if closed or in_review:
                    self.add_pr(team, repo, owner, pr_title_final, body, branch, done_at, closed, pr_milestone)
                    if closed and rng.random() < 0.15:
                        follow_day = done_at + timedelta(days=rng.randint(1, 3))
                        if follow_day <= NOW:
                            follow_title = f"Add tests for {pr_title[0].lower()}{pr_title[1:]}"
                            ref_line = body.splitlines()[-1]
                            self.add_pr(team, repo, owner, follow_title, f"Follow-up.\n\n{ref_line.replace('Closes', 'Refs').replace('Fixes', 'Refs').replace('Resolves', 'Refs')}",
                                        f"{owner}/{slug(follow_title)}", follow_day, True, pr_milestone)

        # Chores and unplanned work: real repos are never 100% milestone-linked.
        for week in range(WEEKS):
            wk = FIRST_WEEK + timedelta(weeks=week)
            if rng.random() < 0.55:
                repo = repos[rng.choice(team["repos"])]
                owner = rng.choice(logins)
                chore = rng.choice(CHORES)
                day = self.at(self.workday(wk, 5), 10, 17)
                self.add_pr(team, repo, owner, chore, "Routine maintenance.", f"{owner}/{slug(chore)}", day, day <= NOW, None)
            if rng.random() < 0.35:
                repo = repos[rng.choice(team["repos"])]
                number = repo.number()
                created = self.at(self.workday(wk, 5))
                fixed = created + timedelta(days=rng.randint(1, 6))
                closed = fixed <= NOW and rng.random() < 0.7
                bug = rng.choice(UNPLANNED_BUGS)
                repo.issues.append({
                    "number": number, "title": bug, "body": f"Reported by support: {bug.lower()}.",
                    "state": "closed" if closed else "open",
                    "html_url": f"https://github.com/{repo.full_name}/issues/{number}",
                    "user": {"login": rng.choice(logins)}, "assignee": {"login": rng.choice(logins)},
                    "labels": [{"name": "bug"}], "milestone": None,
                    "created_at": iso(created), "closed_at": iso(fixed) if closed else None,
                })
                if closed:
                    owner = rng.choice(logins)
                    self.add_pr(team, repo, owner, f"Fix {bug[0].lower()}{bug[1:]}", f"Fixes #{number}",
                                f"{owner}/fix-{slug(bug)}", fixed, True, None)
            if rng.random() < 0.3:
                # Direct commit to the default branch that mentions a Jira key.
                repo = repos[rng.choice(team["repos"])]
                owner = rng.choice(logins)
                when = self.at(self.workday(wk, 5))
                if when <= NOW:
                    ref_key = rng.choice([i["key"] for i in jira_issues if i["fields"]["issuetype"]["name"] != "Epic"])
                    self.add_commit(repo, owner, f"{ref_key} hotfix: tune timeout for upstream calls", when)

        # One abandoned PR per team.
        repo = repos[team["repos"][0]]
        owner = logins[0]
        day = self.at(FIRST_WEEK + timedelta(days=17))
        n = repo.number()
        repo.pulls.append({
            "number": n, "title": "Experiment: switch JSON encoder", "body": "Trying orjson; closing, gains were small.",
            "state": "closed", "html_url": f"https://github.com/{repo.full_name}/pull/{n}",
            "user": {"login": owner}, "head": {"ref": f"{owner}/orjson-experiment"}, "milestone": None,
            "created_at": iso(day - timedelta(days=2)), "merged_at": None, "closed_at": iso(day),
        })

        self.write_team(team, repos, jira_issues, versions)

    def add_pr(self, team, repo: RepoState, owner, title, body, branch, done_at, merged, milestone) -> None:
        rng = self.rng
        n = repo.number()
        created = done_at - timedelta(days=rng.randint(1, 4), hours=rng.randint(0, 6))
        if not merged:
            created = min(created, NOW - timedelta(hours=rng.randint(4, 48)))
        pr = {
            "number": n,
            "title": title,
            "body": body,
            "state": "closed" if merged else "open",
            "html_url": f"https://github.com/{repo.full_name}/pull/{n}",
            "user": {"login": owner},
            "head": {"ref": branch},
            "milestone": milestone,
            "created_at": iso(created),
            "merged_at": iso(done_at) if merged else None,
            "closed_at": iso(done_at) if merged else None,
        }
        repo.pulls.append(pr)
        branch_shas = []
        for c in range(rng.randint(1, 3)):
            sha = self.sha()
            branch_shas.append(sha)
            if merged and team["merge_style"] == "rebase":
                self.add_commit(repo, owner, title if c == 0 else f"Address review feedback on {title[0].lower()}{title[1:]}",
                                created + timedelta(hours=2 + c * 5), sha=sha)
        repo.pr_commits[str(n)] = branch_shas
        if not merged:
            return
        if team["merge_style"] == "squash":
            self.add_commit(repo, owner, f"{title} (#{n})", done_at)
        elif team["merge_style"] == "merge":
            self.add_commit(repo, owner, f"Merge pull request #{n} from {repo.full_name.split('/')[0]}/{branch}\n\n{title}", done_at)

    def add_commit(self, repo: RepoState, login, message, when, sha: str | None = None) -> None:
        sha = sha or self.sha()
        repo.commits.append({
            "sha": sha,
            "html_url": f"https://github.com/{repo.full_name}/commit/{sha}",
            "commit": {"message": message, "author": {"name": login, "date": iso(when)}},
            "author": {"login": login},
        })

    def write_team(self, team, repos, jira_issues, versions) -> None:
        for repo in repos.values():
            d = OUT / "github" / repo.full_name.replace("/", "__")
            d.mkdir(parents=True, exist_ok=True)
            # The issues endpoint also returns PRs; include them so the parser has to filter them out.
            issues = repo.issues + [{**p, "pull_request": {"url": p["html_url"]}, "labels": [], "assignee": None}
                                    for p in repo.pulls[:2]]
            payloads = {
                "milestones.json": repo.milestones,
                "issues.json": sorted(issues, key=lambda x: x["number"], reverse=True),
                "pulls.json": sorted(repo.pulls, key=lambda x: x["number"], reverse=True),
                "commits.json": sorted(repo.commits, key=lambda x: x["commit"]["author"]["date"], reverse=True),
                "pr_commits.json": repo.pr_commits,
            }
            for name, payload in payloads.items():
                (d / name).write_text(json.dumps(payload, indent=1) + "\n")
        d = OUT / "jira" / team["jira"]
        d.mkdir(parents=True, exist_ok=True)
        (d / "search.json").write_text(json.dumps({"issues": jira_issues, "isLast": True}, indent=1) + "\n")
        (d / "versions.json").write_text(json.dumps(versions, indent=1) + "\n")


if __name__ == "__main__":
    Generator().generate()
    print(f"Wrote fixtures to {OUT}")
