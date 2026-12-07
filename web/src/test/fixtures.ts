import type { Milestone, Summary, Team } from "../types";

export const progress = (pct: number, status: Milestone["progress"]["status"] = "in_progress") => ({
  items_total: 10, items_done: pct / 10, percent_complete: pct, prs_merged: 4, prs_open: 1, status,
});

export const teams: Team[] = [
  { key: "payments", name: "Payments", members: { mchen: "Mei Chen" }, github_repos: [], jira_projects: ["PAY"],
    milestones: 3, progress: progress(80), prs_merged: 24, prs_linked_pct: 88, open_bugs: 1, backed_pct: 95 },
  { key: "mobile", name: "Mobile", members: {}, github_repos: [], jira_projects: ["MOB"],
    milestones: 3, progress: progress(50), prs_merged: 21, prs_linked_pct: 81, open_bugs: 2, backed_pct: 100 },
];

export const milestones: Milestone[] = [
  { key: "payments:checkout-v2", title: "Checkout v2", team_key: "payments", team_name: "Payments",
    start_date: "2026-09-28", due_date: "2026-11-06", sources: [], progress: progress(100, "done") },
  { key: "mobile:push", title: "Push Notifications v2", team_key: "mobile", team_name: "Mobile",
    start_date: "2026-11-09", due_date: "2026-12-18", sources: [], progress: progress(60) },
  { key: "mobile:undated", title: "Someday", team_key: "mobile", team_name: "Mobile",
    start_date: null, due_date: null, sources: [], progress: progress(0, "not_started") },
];

export const summary: Summary = {
  id: 1, team_key: "payments", week_start: "2026-10-19", model: "mock-extractive-v1", created_at: "2026-12-07",
  backed: 1, total: 2, event_count: 6,
  sentences: [
    { text: "Merged “Add checkout_v2 rollout flag”.",
      citations: [{ key: "payments-api#5", url: "https://github.com/acme/payments-api/pull/5", title: "Add checkout_v2 rollout flag",
                    type: "pr", action: "merged", valid: true }],
      verification: { status: "supported", reasons: [], valid_sources: ["payments-api#5"] } },
    { text: "Refund errors dropped 40%.",
      citations: [{ key: "PAY-999", url: "", title: "", type: "", action: "", valid: false }],
      verification: { status: "invalid_source", reasons: ["PAY-999 is not part of this team's activity for the week"],
                      valid_sources: [] } },
  ],
};
