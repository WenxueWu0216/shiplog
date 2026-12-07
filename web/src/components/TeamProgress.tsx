import type { Team } from "../types";
import { pct } from "../format";
import { ProgressBar } from "./ProgressBar";

interface Props {
  teams: Team[];
  selected: string | null;
  onSelect: (key: string | null) => void;
}

export function TeamProgress({ teams, selected, onSelect }: Props) {
  return (
    <section className="card" aria-labelledby="teams-title">
      <div className="card-head">
        <h2 id="teams-title">Teams</h2>
        {selected && <button className="link-button" onClick={() => onSelect(null)}>Show all teams</button>}
      </div>
      <ul className="team-list">
        {teams.map((t) => (
          <li key={t.key}>
            <button className={`team-row ${selected === t.key ? "is-selected" : ""}`}
                    aria-pressed={selected === t.key} onClick={() => onSelect(selected === t.key ? null : t.key)}>
              <div className="team-row-top">
                <span className="team-name">{t.name}</span>
                <span className="team-pct">{pct(t.progress.percent_complete)}</span>
              </div>
              <ProgressBar value={t.progress.percent_complete} label={`${t.name} planned work complete`} />
              <div className="team-meta">
                <span>{t.progress.items_done}/{t.progress.items_total} items</span>
                <span>{t.prs_merged} PRs merged</span>
                <span>{pct(t.prs_linked_pct)} linked to milestones</span>
                <span>{t.open_bugs} open {t.open_bugs === 1 ? "bug" : "bugs"}</span>
              </div>
            </button>
          </li>
        ))}
      </ul>
    </section>
  );
}
