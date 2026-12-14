import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ConnectAiBanner } from "@/features/orgs/connect-ai-banner";
import type { OrgRole } from "@/lib/api/types";
import { AI_STATUS, NOTHING_CONNECTED, OWN_KEY, PLATFORM_KEY } from "@/test/agents";
import { apiError, apiFetch, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { renderWithQuery } from "@/test/render";

vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

beforeEach(() => {
  resetAuth();
  apiFetch.mockReset();
});

const renderAs = (role: OrgRole) => renderWithQuery(<ConnectAiBanner orgId="org-1" role={role} />);

describe("ConnectAiBanner", () => {
  it.each([
    ["this server shares its key", PLATFORM_KEY],
    ["a provider is connected", OWN_KEY],
    ["the state cannot be loaded", apiError(500, "internal_error", "Something went wrong.")],
  ])("shows nothing when %s", async (_why, answer) => {
    routeApi({ [AI_STATUS]: answer });
    renderAs("owner");
    await vi.waitFor(() => expect(apiFetch).toHaveBeenCalled());
    expect(screen.queryByText(/Connect an AI provider/)).not.toBeInTheDocument();
  });

  it.each(["owner", "admin"] as const)("tells an %s where to connect one", async (role) => {
    routeApi({ [AI_STATUS]: NOTHING_CONNECTED });
    renderAs(role);
    expect(await screen.findByText("Connect an AI provider to run agents.")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Connections page" })).toHaveAttribute(
      "href",
      "/orgs/org-1/integrations",
    );
  });

  it.each(["developer", "member"] as const)("tells a %s who can", async (role) => {
    routeApi({ [AI_STATUS]: NOTHING_CONNECTED });
    renderAs(role);
    expect(await screen.findByText(/An owner or admin can do this/)).toBeInTheDocument();
    expect(screen.queryByRole("link")).not.toBeInTheDocument();
  });
});
