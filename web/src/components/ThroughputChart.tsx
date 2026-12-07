import { useState } from "react";
import { Bar, BarChart, CartesianGrid, Legend, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import type { ThroughputRow } from "../types";
import { shortDate } from "../format";

const SERIES = [
  { key: "prs_merged", name: "PRs merged", color: "var(--series-1)" },
  { key: "issues_closed", name: "Issues closed", color: "var(--series-2)" },
] as const;

export function ThroughputChart({ rows, title }: { rows: ThroughputRow[]; title: string }) {
  const [showTable, setShowTable] = useState(false);
  const data = rows.map((r) => ({ ...r, label: shortDate(r.week) }));
  return (
    <section className="card" aria-labelledby="throughput-title">
      <div className="card-head">
        <h2 id="throughput-title">{title}</h2>
        <button className="link-button" onClick={() => setShowTable((v) => !v)} aria-expanded={showTable}>
          {showTable ? "Show chart" : "Show table"}
        </button>
      </div>
      {showTable ? (
        <table className="data-table">
          <thead>
            <tr><th>Week of</th><th>PRs merged</th><th>Issues closed</th><th>Issues opened</th><th>Commits</th></tr>
          </thead>
          <tbody>
            {rows.map((r) => (
              <tr key={r.week}>
                <td>{shortDate(r.week)}</td><td>{r.prs_merged}</td><td>{r.issues_closed}</td>
                <td>{r.issues_opened}</td><td>{r.commits}</td>
              </tr>
            ))}
          </tbody>
        </table>
      ) : (
        <div className="chart" data-testid="throughput-chart">
          <ResponsiveContainer width="100%" height={240}>
            <BarChart data={data} barGap={2} barCategoryGap="28%" margin={{ top: 8, right: 8, bottom: 0, left: -16 }}>
              <CartesianGrid vertical={false} stroke="var(--grid)" />
              <XAxis dataKey="label" tickLine={false} axisLine={{ stroke: "var(--axis)" }}
                     tick={{ fill: "var(--text-secondary)", fontSize: 12 }} />
              <YAxis allowDecimals={false} tickLine={false} axisLine={false}
                     tick={{ fill: "var(--text-secondary)", fontSize: 12 }} />
              <Tooltip cursor={{ fill: "var(--hover-wash)" }} contentStyle={{ borderRadius: 8, border: "1px solid var(--border)" }}
                       labelFormatter={(l) => `Week of ${l}`} />
              <Legend iconType="circle" iconSize={8} wrapperStyle={{ fontSize: 12, color: "var(--text-secondary)" }} />
              {SERIES.map((s) => (
                <Bar key={s.key} dataKey={s.key} name={s.name} fill={s.color} radius={[4, 4, 0, 0]} maxBarSize={18} />
              ))}
            </BarChart>
          </ResponsiveContainer>
        </div>
      )}
    </section>
  );
}
