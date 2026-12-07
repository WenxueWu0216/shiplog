import type { Summary } from "../types";
import { pct } from "../format";
import { CitationChip } from "./CitationChip";

const STATUS_TEXT: Record<string, string> = {
  unsupported: "Not supported by its sources",
  invalid_source: "Cites something outside this week",
  no_source: "No source cited",
};

export function SummaryCard({ summary, teamName }: { summary: Summary; teamName: string }) {
  const share = summary.total ? (100 * summary.backed) / summary.total : null;
  return (
    <article className="summary" aria-label={`${teamName} summary`}>
      <header className="summary-head">
        <h3>{teamName}</h3>
        {summary.total > 0 ? (
          <span className={`backing ${summary.backed === summary.total ? "backing-full" : "backing-partial"}`}>
            {summary.backed}/{summary.total} sentences backed ({pct(share)})
          </span>
        ) : null}
      </header>
      {summary.total === 0 ? (
        <p className="muted">No tracked activity this week.</p>
      ) : (
        <ol className="sentences">
          {summary.sentences.map((s, i) => {
            const ok = s.verification.status === "supported";
            return (
              <li key={i} className={ok ? "sentence" : "sentence sentence-flagged"}>
                <span className={ok ? "verdict verdict-ok" : "verdict verdict-flag"}
                      aria-label={ok ? "Verified" : STATUS_TEXT[s.verification.status]}
                      title={ok ? "Every claim matches a cited source" : STATUS_TEXT[s.verification.status]}>
                  {ok ? "✓" : "!"}
                </span>
                <div>
                  <span>{s.text} </span>
                  {s.citations.map((c) => <CitationChip key={c.key} citation={c} />)}
                  {!ok && (
                    <ul className="reasons">
                      {s.verification.reasons.map((r) => <li key={r}>{r}</li>)}
                    </ul>
                  )}
                </div>
              </li>
            );
          })}
        </ol>
      )}
      <footer className="summary-foot muted small">
        {summary.event_count} source events · {summary.model}
      </footer>
    </article>
  );
}
