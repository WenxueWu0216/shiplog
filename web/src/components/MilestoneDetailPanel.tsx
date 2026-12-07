import type { MilestoneDetail } from "../types";
import { pct, shortDate } from "../format";
import { StatusBadge } from "./StatusBadge";

const SOURCE_LABEL = { github_milestone: "GitHub milestone", jira_epic: "Jira epic", jira_fix_version: "Jira fix version" };

export function MilestoneDetailPanel({ detail, onClose }: { detail: MilestoneDetail; onClose: () => void }) {
  return (
    <aside className="drawer" role="dialog" aria-label={`${detail.title} details`}>
      <div className="drawer-head">
        <div>
          <div className="muted small">{detail.team_name}</div>
          <h2>{detail.title}</h2>
          <div className="drawer-meta">
            <StatusBadge status={detail.progress.status} />
            <span>{pct(detail.progress.percent_complete)} of {detail.progress.items_total} items done</span>
            <span>{shortDate(detail.start_date)} → {shortDate(detail.due_date)}</span>
          </div>
        </div>
        <button className="icon-button" onClick={onClose} aria-label="Close">×</button>
      </div>
      <h3>Merged from</h3>
      <ul className="chips">
        {detail.sources.map((s) => (
          <li key={`${s.kind}-${s.ref}`}><a className="chip" href={s.url} target="_blank" rel="noreferrer">{SOURCE_LABEL[s.kind]} · {s.ref}</a></li>
        ))}
      </ul>
      <h3>Issues ({detail.items.length})</h3>
      <ul className="evidence">
        {detail.items.map((i) => (
          <li key={i.key}>
            <a href={i.url} target="_blank" rel="noreferrer" className="mono">{i.key}</a>
            <span className={`state state-${i.state}`}>{i.state === "closed" ? "closed" : i.status || "open"}</span>
            <span className="evidence-title">{i.title}</span>
            <span className="via">via {i.via.replace(/_/g, " ")}</span>
          </li>
        ))}
      </ul>
      <h3>Pull requests ({detail.pull_requests.length})</h3>
      <ul className="evidence">
        {detail.pull_requests.map((p) => (
          <li key={p.key}>
            <a href={p.url} target="_blank" rel="noreferrer" className="mono">{p.key}</a>
            <span className={`state state-${p.state}`}>{p.state}</span>
            <span className="evidence-title">{p.title}</span>
            <span className="via">via {p.via.replace(/_/g, " ")}</span>
          </li>
        ))}
      </ul>
    </aside>
  );
}
