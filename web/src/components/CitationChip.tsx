import type { Citation } from "../types";

export function CitationChip({ citation }: { citation: Citation }) {
  if (!citation.valid) {
    return <span className="cite cite-invalid" title="This key is not in the team's activity for the week">{citation.key}</span>;
  }
  return (
    <a className={`cite cite-${citation.type}`} href={citation.url} target="_blank" rel="noreferrer"
       title={`${citation.type === "pr" ? "PR" : "Issue"} ${citation.action.replace("_", " ")}: ${citation.title}`}>
      {citation.key}
    </a>
  );
}
