import type { Milestone, Team } from "../types";
import { pct } from "../format";

interface Props {
  teams: Team[];
  milestones: Milestone[];
}

export function KpiRow({ teams, milestones }: Props) {
  const merged = teams.reduce((n, t) => n + t.prs_merged, 0);
  const done = teams.reduce((n, t) => n + t.progress.items_done, 0);
  const total = teams.reduce((n, t) => n + t.progress.items_total, 0);
  const shipped = milestones.filter((m) => m.progress.status === "done").length;
  const overdue = milestones.filter((m) => m.progress.status === "overdue").length;
  const backedTeams = teams.filter((t) => t.backed_pct !== null);
  const backed = backedTeams.length
    ? backedTeams.reduce((n, t) => n + (t.backed_pct ?? 0), 0) / backedTeams.length
    : null;

  const tiles = [
    { label: "PRs merged", value: String(merged), note: `${teams.length} teams` },
    { label: "Planned work done", value: pct(total ? (100 * done) / total : 0), note: `${done} of ${total} linked items` },
    { label: "Milestones shipped", value: `${shipped}/${milestones.length}`, note: overdue ? `${overdue} overdue` : "none overdue" },
    { label: "Summary sentences backed", value: pct(backed, 1), note: "by a verified source" },
  ];
  return (
    <section className="kpis" aria-label="Key numbers">
      {tiles.map((t) => (
        <div key={t.label} className="kpi card">
          <div className="kpi-label">{t.label}</div>
          <div className="kpi-value">{t.value}</div>
          <div className="kpi-note">{t.note}</div>
        </div>
      ))}
    </section>
  );
}
