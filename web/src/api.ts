import type { EvalResult, Health, Milestone, MilestoneDetail, Summary, Team, ThroughputRow } from "./types";

export class ApiError extends Error {
  constructor(public status: number, message: string) {
    super(message);
  }
}

async function get<T>(path: string, params: Record<string, string | undefined> = {}): Promise<T> {
  const query = new URLSearchParams();
  for (const [k, v] of Object.entries(params)) if (v) query.set(k, v);
  const qs = query.toString();
  const res = await fetch(`/api${path}${qs ? `?${qs}` : ""}`);
  if (!res.ok) throw new ApiError(res.status, `${res.status} ${res.statusText} for ${path}`);
  return res.json() as Promise<T>;
}

export const api = {
  health: () => get<Health>("/health"),
  teams: () => get<Team[]>("/teams"),
  milestones: (team?: string) => get<Milestone[]>("/milestones", { team }),
  milestone: (key: string) => get<MilestoneDetail>(`/milestones/${encodeURIComponent(key)}`),
  weeks: () => get<string[]>("/weeks"),
  throughput: (team?: string) => get<ThroughputRow[]>("/throughput", { team }),
  summaries: (week?: string, team?: string) => get<Summary[]>("/summaries", { week, team }),
  evaluation: () => get<EvalResult>("/eval").catch((e) => (e instanceof ApiError && e.status === 404 ? null : Promise.reject(e))),
};
