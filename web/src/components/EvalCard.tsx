import type { EvalResult } from "../types";
import { pct } from "../format";

export function EvalCard({ result }: { result: EvalResult }) {
  const labeled = result.labeled_verifier_check;
  return (
    <section className="card eval" aria-labelledby="eval-title">
      <div className="card-head">
        <h2 id="eval-title">Evaluation</h2>
        <span className="muted small">{result.reports} reports · {result.llm_mode} ({result.model})</span>
      </div>
      <div className="eval-grid">
        <div>
          <div className="kpi-value">{pct(result.backed_share_pct, 1)}</div>
          <div className="kpi-note">{result.backed_sentences}/{result.sentences} sentences backed</div>
        </div>
        {labeled && (
          <>
            <div>
              <div className="kpi-value">{pct(labeled.unsupported_caught_pct, 1)}</div>
              <div className="kpi-note">bad sentences caught (hand-labeled set)</div>
            </div>
            <div>
              <div className="kpi-value">{pct(labeled.supported_wrongly_flagged_pct, 1)}</div>
              <div className="kpi-note">good sentences wrongly flagged</div>
            </div>
          </>
        )}
      </div>
      {result.llm_mode === "mock" && (
        <p className="muted small">
          Generated with the offline mock summarizer, so the backing rate checks the pipeline rather than a model.
          Run <code>SHIPLOG_LLM=anthropic python -m shiplog eval</code> for a Claude Haiku measurement.
        </p>
      )}
    </section>
  );
}
