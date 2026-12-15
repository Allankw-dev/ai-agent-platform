import { screen, within } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { OrgProvider } from "@/features/orgs/org-context";
import { OrgOverview } from "@/features/orgs/org-overview";
import type { OrgRole, Organization } from "@/lib/api/types";
import { agent, listItem, pageOf } from "@/test/agents";
import { apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { approval } from "@/test/approvals";
import { resetAuth } from "@/test/auth-mock";
import { resetNavigation } from "@/test/next-navigation";
import { renderWithQuery } from "@/test/render";
import { run } from "@/test/runs";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const ORG: Organization = {
  id: "org-1",
  name: "Acme Inc",
  slug: "acme-inc",
  created_at: "2026-11-01T00:00:00Z",
  role: "owner",
};
const BASE = "/organizations/org-1";
const USAGE = {
  limits: {
    max_concurrent_runs: 10,
    daily_token_quota: 1_000_000,
    daily_cost_quota_usd: null,
    customized: false,
    updated_at: null,
  },
  today: {
    input_tokens: 200_000,
    output_tokens: 50_000,
    cost_usd: 0.42,
    unpriced_tokens: 0,
    reserved_tokens: 0,
    busy_runs: 2,
    resets_at: "2026-12-16T00:00:00Z",
  },
  days: [],
  by_agent: [],
};

function serve(overrides: Record<string, unknown> = {}) {
  routeApi({
    [`GET ${BASE}/setup`]: { ai_ready: true, agent_id: "a1", answered: true },
    [`GET ${BASE}/approvals`]: pageOf([
      approval({ id: "p1", agent_name: "Daily figures", tool_name: "Send Slack message" }),
    ]),
    [`GET ${BASE}/runs`]: pageOf([
      run({ id: "r1", agent_name: "Price and VAT helper", status: "succeeded" }),
      run({ id: "r2", agent_name: "Daily figures", status: "awaiting_approval" }),
    ]),
    [`GET ${BASE}/usage`]: USAGE,
    [`GET ${BASE}/agents`]: pageOf([
      listItem(agent({ id: "a1", name: "Price and VAT helper" })),
      listItem(agent({ id: "a2", name: "Daily figures" })),
    ]),
    ...overrides,
  });
}
const show = (role: OrgRole = "owner") =>
  renderWithQuery(
    <OrgProvider value={{ ...ORG, role }}>
      <OrgOverview />
    </OrgProvider>,
  );
const panel = (name: string) => within(screen.getByRole("region", { name }));

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
});

describe("the Overview", () => {
  it("puts what is waiting first, with a way to review it", async () => {
    serve();
    show();
    expect(await screen.findByRole("link", { name: /Review.*Send Slack message/ })).toHaveAttribute(
      "href",
      "/orgs/org-1/approvals/p1",
    );
    expect(panel("Waiting for you")).toBeTruthy();
  });

  it("says plainly when nothing is waiting", async () => {
    serve({ [`GET ${BASE}/approvals`]: pageOf([]) });
    show();
    expect(await screen.findByText(/Nothing is waiting/)).toBeInTheDocument();
  });

  it("shows the latest runs, each linked, with how they ended", async () => {
    serve();
    show();
    const runs = panel("Latest runs");
    expect(await runs.findByRole("link", { name: /Price and VAT helper/ })).toHaveAttribute(
      "href",
      "/orgs/org-1/runs/r1",
    );
    expect(runs.getByText("Succeeded")).toBeInTheDocument();
    expect(runs.getByText("Waiting for approval")).toBeInTheDocument();
  });

  it("shows today's use against the daily limit", async () => {
    serve();
    show();
    const today = panel("Today");
    expect(await today.findByText("250,000 of 1,000,000 tokens")).toBeInTheDocument();
    expect(today.getByRole("progressbar")).toHaveAttribute("aria-valuenow", "25");
    expect(today.getByText("2 of 10 runs going now")).toBeInTheDocument();
  });

  it("lists the agents and offers a new one to those who may make it", async () => {
    serve();
    show();
    expect(await panel("Agents").findByRole("link", { name: "Daily figures" })).toBeInTheDocument();
    expect(panel("Agents").getByRole("link", { name: "New agent" })).toBeInTheDocument();
  });

  it("asks a member only for what a member may see", async () => {
    serve();
    show("member");
    await panel("Agents").findByRole("link", { name: "Daily figures" });
    expect(screen.queryByRole("region", { name: "Waiting for you" })).not.toBeInTheDocument();
    expect(screen.queryByRole("region", { name: "Today" })).not.toBeInTheDocument();
    expect(panel("Agents").queryByRole("link", { name: "New agent" })).not.toBeInTheDocument();
    expect(callsTo("GET", `${BASE}/approvals`)).toHaveLength(0);
    expect(callsTo("GET", `${BASE}/usage`)).toHaveLength(0);
  });

  it("keeps the settings off the Overview", async () => {
    serve();
    show();
    await panel("Agents").findByRole("link", { name: "Daily figures" });
    expect(screen.queryByText("Delete organization")).not.toBeInTheDocument();
    expect(screen.queryByLabelText("Name")).not.toBeInTheDocument();
  });
});
