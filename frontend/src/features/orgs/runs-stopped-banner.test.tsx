import { screen } from "@testing-library/react";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RunsStoppedBanner } from "@/features/orgs/runs-stopped-banner";
import type { OrgRole, RunControl } from "@/lib/api/types";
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

const STATE = "GET /organizations/org-1/run-controls";
const control = (stopped: boolean): RunControl => ({
  stopped,
  stopped_at: stopped ? "2026-12-02T10:30:00Z" : null,
  stopped_by_id: stopped ? "u-1" : null,
  stopped_by_name: stopped ? "Wanjiru" : null,
});

beforeEach(() => {
  resetAuth();
  apiFetch.mockReset();
});

function renderAs(role: OrgRole) {
  return renderWithQuery(<RunsStoppedBanner orgId="org-1" role={role} />);
}

describe("RunsStoppedBanner", () => {
  it("shows nothing while runs are going", async () => {
    routeApi({ [STATE]: control(false) });
    renderAs("admin");
    await vi.waitFor(() => expect(apiFetch).toHaveBeenCalled());
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it("shows nothing when the state cannot be loaded", async () => {
    routeApi({ [STATE]: apiError(500, "internal_error", "Something went wrong.") });
    renderAs("admin");
    await vi.waitFor(() => expect(apiFetch).toHaveBeenCalled());
    expect(screen.queryByRole("alert")).not.toBeInTheDocument();
  });

  it.each(["owner", "admin"] as const)("tells an %s where to resume", async (role) => {
    routeApi({ [STATE]: control(true) });
    renderAs(role);
    expect(await screen.findByRole("alert")).toHaveTextContent("Runs are stopped.");
    expect(screen.getByRole("link", { name: "Usage page" })).toHaveAttribute(
      "href",
      "/orgs/org-1/usage",
    );
  });

  it.each(["developer", "member"] as const)(
    "tells a %s who can resume, with no link",
    async (role) => {
      routeApi({ [STATE]: control(true) });
      renderAs(role);
      expect(await screen.findByRole("alert")).toHaveTextContent(
        "No agent can start a run until an owner or admin resumes them.",
      );
      expect(screen.queryByRole("link")).not.toBeInTheDocument();
    },
  );
});
