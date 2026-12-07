import { render, screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { vi } from "vitest";
import App from "../App";
import { api } from "../api";
import { milestones, summary, teams } from "./fixtures";

const responses: Record<string, unknown> = {
  "/api/health": { status: "ok", llm_mode: "mock", model: "mock-extractive-v1", source: "fixtures", as_of: "2026-12-06" },
  "/api/teams": teams,
  "/api/milestones": milestones,
  "/api/weeks": ["2026-10-12", "2026-10-19"],
  "/api/throughput": [{ week: "2026-10-19", prs_merged: 3, issues_closed: 2, issues_opened: 1, commits: 5 }],
  "/api/summaries": [summary],
  "/api/milestones/payments%3Acheckout-v2": { ...milestones[0], items: [], pull_requests: [
    { key: "payments-api#5", title: "Add checkout_v2 rollout flag", state: "merged", url: "#", author: "aokafor", via: "issue PAY-125" },
  ] },
};

function mockFetch(eval404 = true) {
  return vi.fn(async (input: RequestInfo | URL) => {
    const url = String(input);
    const path = url.split("?")[0];
    if (path === "/api/eval" && eval404) return new Response("{}", { status: 404 });
    if (!(path in responses)) return new Response("{}", { status: 500, statusText: "Server Error" });
    return new Response(JSON.stringify(responses[path]), { status: 200 });
  });
}

afterEach(() => vi.unstubAllGlobals());

test("api client builds query strings and treats a missing eval as null", async () => {
  const fetchMock = mockFetch();
  vi.stubGlobal("fetch", fetchMock);
  await api.summaries("2026-10-19", "payments");
  expect(fetchMock).toHaveBeenCalledWith("/api/summaries?week=2026-10-19&team=payments");
  await expect(api.evaluation()).resolves.toBeNull();
});

test("api client surfaces server errors", async () => {
  vi.stubGlobal("fetch", mockFetch());
  await expect(api.milestone("missing")).rejects.toThrow("500");
});

test("dashboard loads data, filters by team and opens a milestone", async () => {
  const fetchMock = mockFetch();
  vi.stubGlobal("fetch", fetchMock);
  render(<App />);
  expect(await screen.findByText("Offline mock LLM")).toBeInTheDocument();
  expect(await screen.findByRole("article", { name: "Payments summary" })).toBeInTheDocument();
  expect(fetchMock).toHaveBeenCalledWith("/api/summaries?week=2026-10-19");

  await userEvent.click(screen.getByRole("button", { name: "Mobile" }));
  expect(fetchMock).toHaveBeenCalledWith("/api/throughput?team=mobile");
  expect(screen.queryByRole("button", { name: /Checkout v2/ })).toBeNull();

  await userEvent.click(screen.getByRole("button", { name: "All teams" }));
  await userEvent.click(screen.getByRole("button", { name: /Checkout v2: 100% complete/ }));
  expect(await screen.findByRole("dialog", { name: "Checkout v2 details" })).toBeInTheDocument();
  expect(screen.getByText("via issue PAY-125")).toBeInTheDocument();
});
