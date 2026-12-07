import type { Milestone } from "../types";
import { daysBetween, pct, shortDate } from "../format";
import { StatusBadge } from "./StatusBadge";

interface Props {
  milestones: Milestone[];
  asOf: string | null;
  showTeam: boolean;
  onOpen: (key: string) => void;
}

function monthTicks(start: string, end: string): string[] {
  const ticks: string[] = [];
  const d = new Date(`${start.slice(0, 7)}-01T00:00:00Z`);
  d.setUTCMonth(d.getUTCMonth() + 1);
  while (d.toISOString().slice(0, 10) <= end) {
    ticks.push(d.toISOString().slice(0, 10));
    d.setUTCMonth(d.getUTCMonth() + 1);
  }
  return ticks;
}

export function MilestoneTimeline({ milestones, asOf, showTeam, onOpen }: Props) {
  const dated = milestones.filter((m) => m.start_date && m.due_date);
  if (!dated.length) return <section className="card"><h2>Milestones</h2><p className="muted">No dated milestones.</p></section>;

  const starts = dated.map((m) => m.start_date!).sort();
  const ends = dated.map((m) => m.due_date!).concat(asOf ? [asOf] : []).sort();
  const lo = starts[0];
  const hi = ends[ends.length - 1];
  // Leave room on the right for the percentage label after the last bar.
  const span = Math.max(daysBetween(lo, hi), 1) * 1.1;
  const x = (iso: string) => (100 * daysBetween(lo, iso)) / span;

  return (
    <section className="card" aria-labelledby="timeline-title">
      <div className="card-head">
        <h2 id="timeline-title">Milestone timeline</h2>
        <span className="muted small">Bar = planned window · fill = share of linked items done</span>
      </div>
      <div className="timeline">
        <div className="timeline-row timeline-axis" aria-hidden="true">
          <div className="timeline-label" />
          <div className="timeline-track">
            {monthTicks(lo, hi).map((t) => (
              <span key={t} className="timeline-tick" style={{ left: `${x(t)}%` }}>{shortDate(t).split(" ")[0]}</span>
            ))}
          </div>
        </div>
        {dated.map((m) => {
          const left = x(m.start_date!);
          const width = Math.max(x(m.due_date!) - left, 1.5);
          return (
            <button key={m.key} className="timeline-row timeline-item" onClick={() => onOpen(m.key)}
                    aria-label={`${m.title}: ${pct(m.progress.percent_complete)} complete, due ${shortDate(m.due_date)}`}>
              <div className="timeline-label">
                <span className="timeline-title">{m.title}</span>
                <span className="timeline-sub">
                  {showTeam && <span>{m.team_name} · </span>}due {shortDate(m.due_date)}
                </span>
              </div>
              <div className="timeline-track">
                {asOf && <span className="timeline-today" style={{ left: `${x(asOf)}%` }} />}
                <span className={`timeline-bar bar-${m.progress.status}`} style={{ left: `${left}%`, width: `${width}%` }}
                      title={`${shortDate(m.start_date)} → ${shortDate(m.due_date)}`}>
                  <span className="timeline-fill" style={{ width: `${m.progress.percent_complete}%` }} />
                </span>
                <span className="timeline-value" style={{ left: `calc(${left + width}% + 8px)` }}>
                  {pct(m.progress.percent_complete)}
                </span>
              </div>
              <div className="timeline-status"><StatusBadge status={m.progress.status} /></div>
            </button>
          );
        })}
        {asOf && (
          <div className="timeline-row timeline-foot" aria-hidden="true">
            <div className="timeline-label" />
            <div className="timeline-track">
              <span className="timeline-today-label" style={{ left: `${x(asOf)}%` }}>as of {shortDate(asOf)}</span>
            </div>
          </div>
        )}
      </div>
    </section>
  );
}
