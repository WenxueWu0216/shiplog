import type { Summary, Team } from "../types";
import { weekLabel } from "../format";
import { SummaryCard } from "./SummaryCard";

interface Props {
  weeks: string[];
  week: string | null;
  onWeek: (week: string) => void;
  summaries: Summary[];
  teams: Team[];
}

export function WeeklySummaries({ weeks, week, onWeek, summaries, teams }: Props) {
  const names = Object.fromEntries(teams.map((t) => [t.key, t.name]));
  return (
    <section className="card" aria-labelledby="summaries-title">
      <div className="card-head">
        <h2 id="summaries-title">Weekly summaries</h2>
        <label className="select-label">
          Week
          <select value={week ?? ""} onChange={(e) => onWeek(e.target.value)}>
            {[...weeks].reverse().map((w) => <option key={w} value={w}>{weekLabel(w)}</option>)}
          </select>
        </label>
      </div>
      <p className="muted small intro">
        Every sentence cites the PRs and issues it came from. The verifier checks each one against its sources and flags
        anything it can't back up.
      </p>
      {summaries.length === 0 ? (
        <p className="muted">No summaries for this week yet.</p>
      ) : (
        <div className="summary-grid">
          {summaries.map((s) => <SummaryCard key={s.id} summary={s} teamName={names[s.team_key] ?? s.team_key} />)}
        </div>
      )}
    </section>
  );
}
