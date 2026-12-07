import { useEffect, useMemo, useState } from "react";
import { api } from "./api";
import type { EvalResult, Health, Milestone, MilestoneDetail, Summary, Team, ThroughputRow } from "./types";
import { shortDate } from "./format";
import { EvalCard } from "./components/EvalCard";
import { KpiRow } from "./components/KpiRow";
import { MilestoneDetailPanel } from "./components/MilestoneDetailPanel";
import { MilestoneTimeline } from "./components/MilestoneTimeline";
import { TeamProgress } from "./components/TeamProgress";
import { ThroughputChart } from "./components/ThroughputChart";
import { WeeklySummaries } from "./components/WeeklySummaries";

export default function App() {
  const [health, setHealth] = useState<Health | null>(null);
  const [teams, setTeams] = useState<Team[]>([]);
  const [milestones, setMilestones] = useState<Milestone[]>([]);
  const [weeks, setWeeks] = useState<string[]>([]);
  const [evalResult, setEvalResult] = useState<EvalResult | null>(null);
  const [team, setTeam] = useState<string | null>(null);
  const [week, setWeek] = useState<string | null>(null);
  const [throughput, setThroughput] = useState<ThroughputRow[]>([]);
  const [summaries, setSummaries] = useState<Summary[]>([]);
  const [detail, setDetail] = useState<MilestoneDetail | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    Promise.all([api.health(), api.teams(), api.milestones(), api.weeks(), api.evaluation()])
      .then(([h, t, m, w, e]) => {
        setHealth(h);
        setTeams(t);
        setMilestones(m);
        setWeeks(w);
        setWeek(w[w.length - 1] ?? null);
        setEvalResult(e);
      })
      .catch((e: Error) => setError(e.message));
  }, []);

  useEffect(() => {
    api.throughput(team ?? undefined).then(setThroughput).catch((e: Error) => setError(e.message));
  }, [team]);

  useEffect(() => {
    if (!week) return;
    api.summaries(week, team ?? undefined).then(setSummaries).catch((e: Error) => setError(e.message));
  }, [week, team]);

  const visibleTeams = useMemo(() => (team ? teams.filter((t) => t.key === team) : teams), [teams, team]);
  const visibleMilestones = useMemo(
    () => (team ? milestones.filter((m) => m.team_key === team) : milestones),
    [milestones, team],
  );
  const teamName = teams.find((t) => t.key === team)?.name;

  const openMilestone = (key: string) => api.milestone(key).then(setDetail).catch((e: Error) => setError(e.message));

  return (
    <div className="app">
      <header className="topbar">
        <div className="brand">
          <span className="logo" aria-hidden="true">⛴</span>
          <div>
            <h1>ShipLog</h1>
            <div className="muted small">Delivery progress, grounded in PRs and issues</div>
          </div>
        </div>
        <div className="topbar-meta">
          {health && (
            <>
              <span className="pill">{health.source === "fixtures" ? "Sample data" : health.source}</span>
              <span className="pill">{health.llm_mode === "mock" ? "Offline mock LLM" : health.model}</span>
              {health.as_of && <span className="muted small">Data as of {shortDate(health.as_of)}</span>}
            </>
          )}
        </div>
      </header>

      {error && <div className="error" role="alert">Could not load data: {error}</div>}

      <nav className="team-tabs" aria-label="Team filter">
        <button className={team === null ? "tab is-active" : "tab"} onClick={() => setTeam(null)}>All teams</button>
        {teams.map((t) => (
          <button key={t.key} className={team === t.key ? "tab is-active" : "tab"} onClick={() => setTeam(t.key)}>
            {t.name}
          </button>
        ))}
      </nav>

      <main>
        <KpiRow teams={visibleTeams} milestones={visibleMilestones} />
        <div className="grid-2">
          <TeamProgress teams={teams} selected={team} onSelect={setTeam} />
          <ThroughputChart rows={throughput} title={`Weekly throughput${teamName ? ` · ${teamName}` : ""}`} />
        </div>
        <MilestoneTimeline milestones={visibleMilestones} asOf={health?.as_of ?? null} showTeam={!team}
                           onOpen={openMilestone} />
        <WeeklySummaries weeks={weeks} week={week} onWeek={setWeek} summaries={summaries} teams={teams} />
        {evalResult && <EvalCard result={evalResult} />}
      </main>

      {detail && <MilestoneDetailPanel detail={detail} onClose={() => setDetail(null)} />}
    </div>
  );
}
