export type Status = "done" | "in_progress" | "overdue" | "not_started";

export interface Progress {
  items_total: number;
  items_done: number;
  percent_complete: number;
  prs_merged: number;
  prs_open: number;
  status: Status;
}

export interface Team {
  key: string;
  name: string;
  members: Record<string, string>;
  github_repos: string[];
  jira_projects: string[];
  milestones: number;
  progress: Progress;
  prs_merged: number;
  prs_linked_pct: number;
  open_bugs: number;
  backed_pct: number | null;
}

export interface MilestoneSourceRef {
  kind: "github_milestone" | "jira_epic" | "jira_fix_version";
  ref: string;
  url: string;
}

export interface Milestone {
  key: string;
  title: string;
  team_key: string;
  team_name: string;
  start_date: string | null;
  due_date: string | null;
  sources: MilestoneSourceRef[];
  progress: Progress;
}

export interface MilestoneDetail extends Milestone {
  items: { key: string; title: string; kind: string; state: string; status: string; url: string; assignee: string; via: string }[];
  pull_requests: { key: string; title: string; state: string; url: string; author: string; via: string }[];
}

export interface ThroughputRow {
  week: string;
  prs_merged: number;
  issues_closed: number;
  issues_opened: number;
  commits: number;
}

export interface Citation {
  key: string;
  url: string;
  title: string;
  type: string;
  action: string;
  valid: boolean;
}

export interface Sentence {
  text: string;
  citations: Citation[];
  verification: {
    status: "supported" | "unsupported" | "invalid_source" | "no_source";
    reasons: string[];
    valid_sources: string[];
  };
}

export interface Summary {
  id: number;
  team_key: string;
  week_start: string;
  model: string;
  created_at: string;
  sentences: Sentence[];
  backed: number;
  total: number;
  event_count: number;
}

export interface Health {
  status: string;
  llm_mode: string;
  model: string;
  source: string;
  as_of: string | null;
}

export interface EvalResult {
  llm_mode: string;
  model: string;
  reports: number;
  sentences: number;
  backed_sentences: number;
  backed_share_pct: number;
  verifier_sensitivity: { overall_detection_rate_pct: number };
  labeled_verifier_check: {
    sentences: number;
    unsupported_caught_pct: number;
    supported_wrongly_flagged_pct: number;
    precision_of_backed_pct: number;
  } | null;
}
