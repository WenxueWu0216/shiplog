import { render, screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import { CitationChip } from "../components/CitationChip";
import { KpiRow } from "../components/KpiRow";
import { MilestoneTimeline } from "../components/MilestoneTimeline";
import { ProgressBar } from "../components/ProgressBar";
import { StatusBadge } from "../components/StatusBadge";
import { SummaryCard } from "../components/SummaryCard";
import { TeamProgress } from "../components/TeamProgress";
import { ThroughputChart } from "../components/ThroughputChart";
import { WeeklySummaries } from "../components/WeeklySummaries";
import { milestones, summary, teams } from "./fixtures";

describe("StatusBadge and ProgressBar", () => {
  test("status pairs an icon with a text label", () => {
    render(<StatusBadge status="overdue" />);
    expect(screen.getByText("Overdue")).toBeInTheDocument();
  });

  test("progress bar clamps and exposes its value", () => {
    render(<ProgressBar value={140} label="Payments" />);
    expect(screen.getByRole("progressbar", { name: "Payments" })).toHaveAttribute("aria-valuenow", "100");
  });
});

describe("CitationChip", () => {
  test("valid citation links to its source", () => {
    render(<CitationChip citation={summary.sentences[0].citations[0]} />);
    const link = screen.getByRole("link", { name: "payments-api#5" });
    expect(link).toHaveAttribute("href", "https://github.com/acme/payments-api/pull/5");
    expect(link).toHaveAttribute("target", "_blank");
    expect(link.getAttribute("title")).toContain("PR merged");
  });

  test("invalid citation is not a link", () => {
    render(<CitationChip citation={summary.sentences[1].citations[0]} />);
    expect(screen.queryByRole("link")).toBeNull();
    expect(screen.getByText("PAY-999")).toHaveClass("cite-invalid");
  });
});

describe("SummaryCard", () => {
  test("shows sentences with clickable citations and the backing count", () => {
    render(<SummaryCard summary={summary} teamName="Payments" />);
    expect(screen.getByText(/1\/2 sentences backed/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "payments-api#5" })).toBeInTheDocument();
    expect(screen.getAllByRole("listitem").length).toBeGreaterThanOrEqual(2);
  });

  test("flags unbacked sentences with the verifier's reasons", () => {
    render(<SummaryCard summary={summary} teamName="Payments" />);
    expect(screen.getByLabelText("Cites something outside this week")).toBeInTheDocument();
    expect(screen.getByText(/PAY-999 is not part of this team's activity/)).toBeInTheDocument();
    expect(screen.getByLabelText("Verified")).toBeInTheDocument();
  });

  test("empty week says so", () => {
    render(<SummaryCard summary={{ ...summary, sentences: [], total: 0, backed: 0 }} teamName="Payments" />);
    expect(screen.getByText("No tracked activity this week.")).toBeInTheDocument();
  });
});

describe("KpiRow", () => {
  test("aggregates team and milestone numbers", () => {
    render(<KpiRow teams={teams} milestones={milestones} />);
    expect(screen.getByText("45")).toBeInTheDocument(); // 24 + 21 PRs merged
    expect(screen.getByText("1/3")).toBeInTheDocument(); // milestones shipped
    expect(screen.getByText("97.5%")).toBeInTheDocument(); // mean backed share
  });
});

describe("TeamProgress", () => {
  test("renders a row per team and toggles selection", async () => {
    const onSelect = vi.fn();
    render(<TeamProgress teams={teams} selected={null} onSelect={onSelect} />);
    expect(screen.getByText("88% linked to milestones")).toBeInTheDocument();
    expect(screen.getByText("1 open bug")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: /Mobile/ }));
    expect(onSelect).toHaveBeenCalledWith("mobile");
  });

  test("clicking the selected team clears the filter", async () => {
    const onSelect = vi.fn();
    render(<TeamProgress teams={teams} selected="payments" onSelect={onSelect} />);
    await userEvent.click(screen.getByRole("button", { name: /Payments/ }));
    expect(onSelect).toHaveBeenCalledWith(null);
  });
});

describe("MilestoneTimeline", () => {
  test("draws dated milestones with progress and status", () => {
    render(<MilestoneTimeline milestones={milestones} asOf="2026-12-06" showTeam onOpen={() => {}} />);
    const row = screen.getByRole("button", { name: /Push Notifications v2: 60% complete, due Dec 18/ });
    expect(within(row).getByText("In progress")).toBeInTheDocument();
    expect(within(row).getByText("Mobile ·")).toBeInTheDocument();
    expect(screen.queryByText("Someday")).toBeNull();
    expect(screen.getByText("as of Dec 6")).toBeInTheDocument();
  });

  test("opens a milestone on click", async () => {
    const onOpen = vi.fn();
    render(<MilestoneTimeline milestones={milestones} asOf={null} showTeam={false} onOpen={onOpen} />);
    await userEvent.click(screen.getByRole("button", { name: /Checkout v2/ }));
    expect(onOpen).toHaveBeenCalledWith("payments:checkout-v2");
  });

  test("bar geometry follows dates", () => {
    const { container } = render(<MilestoneTimeline milestones={milestones.slice(0, 2)} asOf={null} showTeam onOpen={() => {}} />);
    const bars = container.querySelectorAll<HTMLElement>(".timeline-bar");
    expect(bars[0].style.left).toBe("0%");
    expect(parseFloat(bars[1].style.left)).toBeGreaterThan(40);
  });

  test("handles no dated milestones", () => {
    render(<MilestoneTimeline milestones={[milestones[2]]} asOf={null} showTeam onOpen={() => {}} />);
    expect(screen.getByText("No dated milestones.")).toBeInTheDocument();
  });
});

describe("ThroughputChart", () => {
  test("offers a table view with every value", async () => {
    const rows = [
      { week: "2026-10-05", prs_merged: 4, issues_closed: 3, issues_opened: 5, commits: 9 },
      { week: "2026-10-12", prs_merged: 11, issues_closed: 6, issues_opened: 2, commits: 14 },
    ];
    render(<ThroughputChart rows={rows} title="Weekly throughput" />);
    expect(screen.getByTestId("throughput-chart")).toBeInTheDocument();
    await userEvent.click(screen.getByRole("button", { name: "Show table" }));
    const table = screen.getByRole("table");
    expect(within(table).getByText("Oct 12")).toBeInTheDocument();
    expect(within(table).getByText("11")).toBeInTheDocument();
  });
});

describe("WeeklySummaries", () => {
  test("lists newest week first and reports changes", async () => {
    const onWeek = vi.fn();
    render(<WeeklySummaries weeks={["2026-10-12", "2026-10-19"]} week="2026-10-19" onWeek={onWeek}
                            summaries={[summary]} teams={teams} />);
    const select = screen.getByRole("combobox");
    expect(within(select).getAllByRole("option")[0]).toHaveTextContent("Oct 19");
    await userEvent.selectOptions(select, "2026-10-12");
    expect(onWeek).toHaveBeenCalledWith("2026-10-12");
    expect(screen.getByRole("article", { name: "Payments summary" })).toBeInTheDocument();
  });
});
