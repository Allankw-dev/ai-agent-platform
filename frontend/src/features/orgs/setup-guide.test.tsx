import { screen, waitFor } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SetupGuide } from "@/features/orgs/setup-guide";
import type { OrgRole, SetupStatus } from "@/lib/api/types";
import { AI_STATUS, NOTHING_CONNECTED } from "@/test/agents";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { renderWithQuery } from "@/test/render";

vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const SETUP = "GET /organizations/org-1/setup";
const START: SetupStatus = { ai_ready: false, agent_id: null, answered: false };

beforeEach(() => {
  resetAuth();
  apiFetch.mockReset();
});

const renderAs = (role: OrgRole) => renderWithQuery(<SetupGuide orgId="org-1" role={role} />);

describe("SetupGuide", () => {
  it.each([
    [START, "Connect an AI account", "/orgs/org-1/integrations?setup=1"],
    [{ ...START, ai_ready: true }, "See the starter agents", "/orgs/org-1/agents/new"],
    [
      { ai_ready: true, agent_id: "a-1", answered: false },
      "Try your agent",
      "/orgs/org-1/agents/a-1",
    ],
  ])("offers one thing to do next (%#)", async (status, label, href) => {
    routeApi({ [SETUP]: status });
    renderAs("owner");
    expect(await screen.findByText("Get your first agent working")).toBeInTheDocument();
    expect(screen.getAllByRole("link")).toHaveLength(1);
    expect(screen.getByRole("link", { name: label })).toHaveAttribute("href", href);
  });

  it("says which steps are done", async () => {
    routeApi({ [SETUP]: { ...START, ai_ready: true } });
    renderAs("owner");
    expect(await screen.findAllByRole("listitem")).toHaveLength(3);
    expect(screen.getAllByText("Done")).toHaveLength(1);
  });

  it.each([
    ["developer", START, "An owner or admin can do this."],
    ["member", START, "An owner or admin can do this."],
    ["member", { ...START, ai_ready: true }, "An owner, admin or developer can do this."],
    [
      "member",
      { ai_ready: true, agent_id: "a-1", answered: false },
      "An owner, admin or developer can do this.",
    ],
  ] as const)(
    "tells a %s who can, instead of a button that fails (%#)",
    async (role, status, text) => {
      routeApi({ [SETUP]: status });
      renderAs(role);
      expect(await screen.findByText(text)).toBeInTheDocument();
      expect(screen.queryByRole("link")).not.toBeInTheDocument();
    },
  );

  it("is gone after the first answer, and then warns if the account stops working", async () => {
    routeApi({
      [SETUP]: { ai_ready: false, agent_id: "a-1", answered: true },
      [AI_STATUS]: NOTHING_CONNECTED,
    });
    renderAs("owner");
    expect(await screen.findByText("Connect an AI provider to run agents.")).toBeInTheDocument();
    expect(screen.queryByText("Get your first agent working")).not.toBeInTheDocument();
  });

  it("shows nothing when the progress cannot be loaded", async () => {
    routeApi({ [SETUP]: apiError(500, "internal_error", "Something went wrong.") });
    const { container } = renderAs("owner");
    await waitFor(() => expect(callsTo("GET", SETUP.slice(4))).toHaveLength(1));
    expect(container).toHaveTextContent("");
  });
});
