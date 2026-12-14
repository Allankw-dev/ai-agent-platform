import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { ActivityPage } from "@/features/activity/activity-page";
import type { ActivityItem, OrgRole } from "@/lib/api/types";
import { ACTIVITY, activityItem } from "@/test/activity";
import { inOrg } from "@/test/agents";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { resetNavigation } from "@/test/next-navigation";
import { renderWithQuery } from "@/test/render";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const render = (role: OrgRole = "owner") => renderWithQuery(inOrg(role, <ActivityPage />));
const calls = () => callsTo("GET", ACTIVITY.slice(4));

/** A moment on the viewer's own clock, so the test does not depend on the machine's time zone. */
const local = (day: number, hour: number) => new Date(2026, 11, day, hour, 4).toISOString();

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
  vi.useFakeTimers({ toFake: ["Date"] });
  vi.setSystemTime(new Date(2026, 11, 15, 12, 0));
});

afterEach(() => {
  vi.useRealTimers();
});

const serve = (items: ActivityItem[], next: string | null = null) =>
  routeApi({ [ACTIVITY]: { items, next } });

describe("the Activity page", () => {
  it("is closed to members, and asks the server for nothing", () => {
    render("member");
    expect(
      screen.getByText(/Only owners, admins and developers can see activity/),
    ).toBeInTheDocument();
    expect(apiFetch).not.toHaveBeenCalled();
  });

  it("lists what happened by day, newest first", async () => {
    serve([
      activityItem({ id: "a", at: local(15, 9) }),
      activityItem({ id: "b", at: local(15, 0), person: "brian" }),
      activityItem({ id: "c", at: local(14, 23), person: "chebet" }),
      activityItem({ id: "d", at: local(12, 8), person: "daudi" }),
      activityItem({ id: "e", at: new Date(2025, 11, 31, 8).toISOString(), person: "edna" }),
    ]);
    render("developer");
    const today = within(await screen.findByRole("region", { name: "Today" }));
    expect(today.getAllByRole("listitem")).toHaveLength(2);
    expect(today.getByText("amina")).toBeInTheDocument();
    expect(
      within(screen.getByRole("region", { name: "Yesterday" })).getByText("chebet"),
    ).toBeInTheDocument();
    expect(screen.getAllByRole("heading", { level: 3 }).map((h) => h.textContent)).toEqual([
      "Today",
      "Yesterday",
      "Saturday, December 12",
      "Wednesday, December 31, 2025",
    ]);
    expect(screen.queryByRole("button", { name: "Show older activity" })).toBeNull();
  });

  it("links what is waiting to its review", async () => {
    serve([
      activityItem({
        action: "approval.requested",
        person: null,
        trigger: null,
        approval_id: "appr-1",
        tool_key: "slack.send_message",
        waiting: true,
      }),
    ]);
    render();
    expect(await screen.findByRole("link", { name: /Review/ })).toHaveAttribute(
      "href",
      "/orgs/org-1/approvals/appr-1",
    );
    expect(screen.getByRole("link", { name: "Price helper" })).toHaveAttribute(
      "href",
      "/orgs/org-1/agents/agent-1",
    );
  });

  it("reads on from where the last page ended", async () => {
    routeApi({
      [ACTIVITY]: ({ query }: { query?: Record<string, unknown> }) =>
        query?.before === "pos-1"
          ? { items: [activityItem({ id: "old", at: local(14, 8), person: "brian" })], next: null }
          : { items: [activityItem({ id: "new", at: local(15, 8) })], next: "pos-1" },
    });
    render();
    await userEvent.click(await screen.findByRole("button", { name: "Show older activity" }));
    expect(await screen.findByText("brian")).toBeInTheDocument();
    expect(screen.getByText("amina")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Show older activity" })).toBeNull();
    expect(calls()).toHaveLength(2);
  });

  it("filters, and says which filter is on", async () => {
    serve([]);
    render();
    const approvals = await screen.findByRole("button", { name: "Approvals" });
    expect(screen.getByRole("button", { name: "Everything" })).toHaveAttribute(
      "aria-pressed",
      "true",
    );
    await userEvent.click(approvals);
    expect(approvals).toHaveAttribute("aria-pressed", "true");
    expect(await screen.findByText("No approvals yet")).toBeInTheDocument();
    await waitFor(() =>
      expect(apiFetch).toHaveBeenLastCalledWith(
        "/organizations/org-1/activity",
        expect.objectContaining({ query: { about: "approvals", before: undefined } }),
      ),
    );
  });

  it("shows why the list could not be loaded", async () => {
    routeApi({ [ACTIVITY]: apiError(500, "boom", "The server had a problem.") });
    render();
    expect(await screen.findByText("The server had a problem.")).toBeInTheDocument();
  });
});
