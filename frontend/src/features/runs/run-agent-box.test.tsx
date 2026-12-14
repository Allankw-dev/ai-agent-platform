import { fireEvent, screen, waitFor } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RunAgentBox } from "@/features/runs/run-agent-box";
import type { AgentStatus, OrgRole } from "@/lib/api/types";
import { inOrg } from "@/test/agents";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { nav, resetNavigation, router } from "@/test/next-navigation";
import { renderWithQuery } from "@/test/render";
import { approval } from "@/test/approvals";
import { run, runDetail } from "@/test/runs";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const START = "/organizations/org-1/agents/agent-1/runs";

function renderBox(role: OrgRole = "developer", status: AgentStatus = "active") {
  return renderWithQuery(
    inOrg(role, <RunAgentBox agentId="agent-1" status={status} version={2} />),
  );
}
const keyOf = (index: number) =>
  (callsTo("POST", START)[index][1] as { headers: Record<string, string> }).headers[
    "Idempotency-Key"
  ];

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
});

describe("RunAgentBox", () => {
  it("starts a run with the message and shows it on the same page", async () => {
    routeApi({
      [`POST ${START}`]: run({ id: "run-9", status: "queued" }),
      "GET /organizations/org-1/runs/run-9": runDetail({ id: "run-9" }),
    });
    renderBox();
    const user = userEvent.setup();
    expect(screen.getByText(/current version \(version 2\)/)).toBeInTheDocument();
    await user.type(screen.getByLabelText("Message"), "What is 2 + 2?");
    await user.click(screen.getByRole("button", { name: "Run agent" }));

    expect(await screen.findByText(/the total is KES 14,500/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "See every step" })).toHaveAttribute(
      "href",
      "/orgs/org-1/runs/run-9",
    );
    // The address names the run, so reloading the page shows it again.
    expect(router.replace).toHaveBeenCalledWith("/orgs/org-1/agents/agent-1?run=run-9", {
      scroll: false,
    });
    expect(router.push).not.toHaveBeenCalled();
    expect(callsTo("POST", START)).toHaveLength(1);
    expect(callsTo("POST", START)[0][1]).toMatchObject({ body: { message: "What is 2 + 2?" } });
    expect(keyOf(0)).toEqual(expect.any(String));
    expect(keyOf(0).length).toBeGreaterThanOrEqual(8);
  });

  it("works for a draft agent too, so it can be tested before it is activated", async () => {
    renderBox("owner", "draft");
    expect(screen.getByRole("button", { name: "Run agent" })).toBeInTheDocument();
  });

  it("will not send a blank message", async () => {
    routeApi({});
    renderBox();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Message"), "   ");
    await user.click(screen.getByRole("button", { name: "Run agent" }));
    expect(screen.getByText("Write a message for the agent.")).toBeInTheDocument();
    expect(apiFetch).not.toHaveBeenCalled();
  });

  it("will not send a message over the limit", async () => {
    routeApi({});
    renderBox();
    fireEvent.change(screen.getByLabelText("Message"), { target: { value: "x".repeat(20_001) } });
    await userEvent.setup().click(screen.getByRole("button", { name: "Run agent" }));
    expect(screen.getByText("Use at most 20,000 characters.")).toBeInTheDocument();
    expect(apiFetch).not.toHaveBeenCalled();
  });

  it("shows why the platform refused and stays on the page", async () => {
    routeApi({
      [`POST ${START}`]: apiError(
        503,
        "ai_not_configured",
        "The gemini provider is not configured on this platform.",
      ),
    });
    renderBox();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Message"), "Hello");
    await user.click(screen.getByRole("button", { name: "Run agent" }));
    expect(
      await screen.findByText("The gemini provider is not configured on this platform."),
    ).toBeInTheDocument();
    expect(router.push).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Run agent" })).toBeEnabled();
  });

  it.each([
    [
      "concurrency_limit_reached",
      "This organization already has 5 runs queued or running (the limit is 5). Wait for one to finish, or ask an owner or admin to raise the limit under Usage.",
    ],
    [
      "daily_quota_reached",
      "This organization has used its daily token quota. It resets at midnight UTC. An owner or admin can raise the quota under Usage.",
    ],
  ])(
    "shows the organization's %s message as written, and lets the person try again",
    async (code, message) => {
      routeApi({ [`POST ${START}`]: apiError(429, code, message) });
      renderBox();
      const user = userEvent.setup();
      await user.type(screen.getByLabelText("Message"), "Hello");
      await user.click(screen.getByRole("button", { name: "Run agent" }));
      expect(await screen.findByText(message)).toBeInTheDocument();
      expect(router.push).not.toHaveBeenCalled();
      expect(screen.getByRole("button", { name: "Run agent" })).toBeEnabled();
    },
  );

  it("reuses the same key when the same message is retried, and a new key for a new message", async () => {
    routeApi({
      [`POST ${START}`]: apiError(
        503,
        "queue_unavailable",
        "The run could not be queued. Try again.",
      ),
    });
    renderBox();
    const user = userEvent.setup();
    await user.type(screen.getByLabelText("Message"), "Hello");
    await user.click(screen.getByRole("button", { name: "Run agent" }));
    await screen.findByText("The run could not be queued. Try again.");
    await user.click(screen.getByRole("button", { name: "Run agent" }));
    await waitFor(() => expect(callsTo("POST", START)).toHaveLength(2));
    expect(keyOf(1)).toBe(keyOf(0));

    await user.type(screen.getByLabelText("Message"), " please");
    await user.click(screen.getByRole("button", { name: "Run agent" }));
    await waitFor(() => expect(callsTo("POST", START)).toHaveLength(3));
    expect(keyOf(2)).not.toBe(keyOf(0));
  });

  it("explains instead of offering a form when the agent is disabled", () => {
    renderBox("owner", "disabled");
    expect(screen.getByText("This agent is disabled. Enable it to run it.")).toBeInTheDocument();
    expect(screen.queryByLabelText("Message")).not.toBeInTheDocument();
  });

  it("explains to members that they can watch but not run", () => {
    renderBox("member");
    expect(
      screen.getByText(/Only owners, admins and developers can run agents/),
    ).toBeInTheDocument();
    expect(screen.queryByLabelText("Message")).not.toBeInTheDocument();
  });
});

describe("trying an agent on its own page", () => {
  const RUN = "GET /organizations/org-1/runs/run-1";
  const APPROVAL = "/organizations/org-1/approvals/appr-1";
  const sum = approval({
    tool_key: "utility.calculate",
    tool_name: "Calculator",
    proposed_input: { expression: "12 * 2150 * 1.16" },
  });
  const waiting = runDetail({
    status: "awaiting_approval",
    output: null,
    finished_at: null,
    pending_approval: {
      id: "appr-1",
      tool_key: "utility.calculate",
      requested_at: "2026-11-22T09:00:00Z",
      expires_at: null,
      seconds_left: null,
    },
  });

  it("starts with the starter's example, ready to send or change", () => {
    nav.search = new URLSearchParams("try=price-helper");
    renderBox();
    expect(screen.getByLabelText("Message")).toHaveValue(
      "A customer orders 12 baskets at 2,150 each. What do they pay in total?",
    );
  });

  it("explains what belongs in the instructions and what in the message", () => {
    renderBox();
    expect(screen.getByText("Instructions: its permanent job")).toBeInTheDocument();
    expect(screen.getByText("Message: one task")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Edit instructions" })).toHaveAttribute(
      "href",
      "/orgs/org-1/agents/agent-1/edit",
    );
  });

  it("shows the run named in the address", async () => {
    nav.search = new URLSearchParams("run=run-1");
    routeApi({ [RUN]: runDetail() });
    renderBox();
    expect(await screen.findByText(/the total is KES 14,500/)).toBeInTheDocument();
  });

  it.each([
    ["belongs to another agent", runDetail({ agent_id: "agent-2" })],
    ["does not exist", apiError(404, "run_not_found", "Run not found.")],
  ])("ignores a run in the address that %s", async (_why, answer) => {
    nav.search = new URLSearchParams("run=run-1");
    routeApi({ [RUN]: answer });
    renderBox();
    await waitFor(() => expect(callsTo("GET", RUN.slice(4))).toHaveLength(1));
    await waitFor(() => expect(screen.queryByText("Result")).not.toBeInTheDocument());
    expect(screen.queryByText(/KES 14,500/)).not.toBeInTheDocument();
  });

  it("lets an admin approve right there, with the same second question, then shows the answer", async () => {
    nav.search = new URLSearchParams("run=run-1");
    let detail = waiting;
    routeApi({
      [RUN]: () => detail,
      [`GET ${APPROVAL}`]: sum,
      [`POST ${APPROVAL}/approve`]: () => {
        detail = runDetail();
        return { ...sum, status: "approved" };
      },
    });
    renderBox("admin");
    const user = userEvent.setup();
    expect(await screen.findByText("The agent stopped to ask you")).toBeInTheDocument();
    expect(await screen.findByText("12 * 2150 * 1.16")).toBeVisible();
    await user.click(screen.getByRole("button", { name: "Approve" }));
    expect(callsTo("POST", `${APPROVAL}/approve`)).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Yes, approve and run it" }));
    expect(await screen.findByText(/the total is KES 14,500/)).toBeInTheDocument();
    expect(callsTo("POST", `${APPROVAL}/approve`)).toHaveLength(1);
    expect(screen.queryByText("The agent stopped to ask you")).not.toBeInTheDocument();
  });

  it("tells a developer who can approve, and offers no button", async () => {
    nav.search = new URLSearchParams("run=run-1");
    routeApi({ [RUN]: waiting, [`GET ${APPROVAL}`]: sum });
    renderBox("developer");
    expect(
      await screen.findByText(/Only owners and admins can approve or reject/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("keeps the rule that a different person must approve", async () => {
    nav.search = new URLSearchParams("run=run-1");
    routeApi({ [RUN]: waiting, [`GET ${APPROVAL}`]: { ...sum, needs_other_approver: true } });
    renderBox("owner");
    expect(await screen.findByText(/You started this run/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Approve" })).not.toBeInTheDocument();
  });

  it("keeps offering the hand-over when a decision was saved but the queue was down", async () => {
    nav.search = new URLSearchParams("run=run-1");
    let detail = waiting;
    routeApi({
      [RUN]: () => detail,
      [`GET ${APPROVAL}`]: sum,
      [`POST ${APPROVAL}/approve`]: () => {
        detail = { ...waiting, pending_approval: null };
        throw apiError(503, "queue_unavailable", "The decision was saved but the run is waiting.");
      },
    });
    renderBox("admin");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Approve" }));
    await user.click(screen.getByRole("button", { name: "Yes, approve and run it" }));
    expect(await screen.findByRole("button", { name: "Try again" })).toBeEnabled();
  });

  it("waits for the run on show before starting another", async () => {
    nav.search = new URLSearchParams("run=run-1&try=price-helper");
    routeApi({ [RUN]: runDetail({ status: "running", output: null, finished_at: null }) });
    renderBox();
    expect(await screen.findByText(/The agent is working/)).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run agent" })).toBeDisabled();
  });

  it("shows why a run failed", async () => {
    nav.search = new URLSearchParams("run=run-1");
    routeApi({ [RUN]: runDetail({ status: "failed", output: null, error: "Out of time." }) });
    renderBox();
    expect(await screen.findByText("Out of time.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Run agent" })).toBeEnabled();
  });
});
