import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ScheduleDetailPage } from "@/features/schedules/schedule-detail-page";
import type { OrgRole, Schedule, ScheduleFire } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { inOrg, pageOf } from "@/test/agents";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { deployment } from "@/test/deployments";
import { nav, resetNavigation, router } from "@/test/next-navigation";
import { renderWithQuery } from "@/test/render";
import { fire, preview, schedule } from "@/test/schedules";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const SCH = "/organizations/org-1/schedules/sch-1";

/** Plays the server for one schedule: changes made through the page show up when it is re-read. */
function serve(
  start: Partial<Schedule> = {},
  fires: ScheduleFire[] = [],
  extra: Record<string, unknown> = {},
) {
  let current = schedule(start);
  routeApi({
    [`GET ${SCH}`]: () => current,
    [`GET ${SCH}/fires`]: () => pageOf(fires),
    [`POST ${SCH}/disable`]: () =>
      (current = { ...current, enabled: false, next_fire_at: null, next_fire_local: null }),
    [`POST ${SCH}/enable`]: () =>
      (current = { ...current, enabled: true, next_fire_at: "2026-12-08T06:00:00Z" }),
    [`PATCH ${SCH}`]: () => (current = { ...current, name: "Renamed" }),
    [`DELETE ${SCH}`]: () => undefined,
    "GET /organizations/org-1/deployments": pageOf([deployment()]),
    "GET /organizations/org-1/schedules/preview": preview(),
    ...extra,
  });
}

const renderPage = (role: OrgRole) => renderWithQuery(inOrg(role, <ScheduleDetailPage />));
const sent = (method: string, path: string) =>
  (callsTo(method, path)[0][1] as { body?: unknown }).body;

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
  nav.params = { orgId: "org-1", scheduleId: "sch-1" };
});

describe("the page", () => {
  it("shows what it runs, when, and what it asks", async () => {
    serve({ missed_total: 3, catch_up: "run_once" });
    renderPage("member");

    expect(await screen.findByRole("heading", { name: "Morning report" })).toBeInTheDocument();
    expect(screen.getByText("On")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Math helper (production)" })).toHaveAttribute(
      "href",
      "/orgs/org-1/deployments/dep-1",
    );
    expect(screen.getAllByText(/Africa\/Nairobi/).length).toBeGreaterThan(0);
    expect(screen.getByText(/Dec 7, 2026, 9:00 AM \(Africa\/Nairobi\)/)).toBeInTheDocument();
    expect(
      screen.getByText((text) =>
        text.includes(`${formatDateTime("2026-12-07T06:00:00Z")} your time`),
      ),
    ).toBeInTheDocument();
    expect(screen.getByText("Summarize yesterday.")).toBeInTheDocument();
    expect(screen.getByText(/run once to catch up\. 3 missed so far/)).toBeInTheDocument();
  });

  it("lists every moment with how it went, and links the run it started", async () => {
    serve({}, [
      fire("1"),
      fire("2", {
        scheduled_for: "2026-12-04T06:00:00Z",
        outcome: "missed",
        run_id: null,
        message: "The scheduler was not running at this time.",
      }),
      fire("3", {
        scheduled_for: "2026-12-03T06:00:00Z",
        outcome: "skipped",
        run_id: null,
        reason: "org_runs_stopped",
        message: "Runs are stopped for this organization.",
      }),
      fire("4", {
        scheduled_for: "2026-12-02T06:00:00Z",
        outcome: "failed",
        run_id: null,
        message: "Something went wrong starting the run.",
      }),
    ]);
    renderPage("member");

    const history = (await screen.findByText("History")).closest("div")!.parentElement!;
    const rows = await within(history).findAllByRole("listitem");
    expect(rows).toHaveLength(4);
    expect(within(rows[0]).getByText("Started")).toBeInTheDocument();
    expect(within(rows[0]).getByRole("link", { name: "View run" })).toHaveAttribute(
      "href",
      "/orgs/org-1/runs/run-1",
    );
    expect(within(rows[1]).getByText("Missed")).toBeInTheDocument();
    expect(
      within(rows[1]).getByText("The scheduler was not running at this time."),
    ).toBeInTheDocument();
    expect(within(rows[2]).getByText("Skipped")).toBeInTheDocument();
    expect(
      within(rows[2]).getByText("Runs are stopped for this organization."),
    ).toBeInTheDocument();
    expect(within(rows[3]).getByText("Failed")).toBeInTheDocument();
    expect(within(rows[1]).queryByRole("link")).not.toBeInTheDocument();
  });

  it("says when it has not been due yet", async () => {
    serve();
    renderPage("member");
    expect(await screen.findByText("It has not been due yet.")).toBeInTheDocument();
  });

  it("shows no way to change it to people who may not", async () => {
    serve();
    renderPage("member");
    await screen.findByRole("heading", { name: "Morning report" });
    expect(screen.queryByText("Manage")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Delete" })).not.toBeInTheDocument();
  });

  it("says when the schedule does not exist", async () => {
    routeApi({ [`GET ${SCH}`]: apiError(404, "schedule_not_found", "Schedule not found.") });
    renderPage("owner");
    expect(await screen.findByText("Schedule not found")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to schedules" })).toHaveAttribute(
      "href",
      "/orgs/org-1/schedules",
    );
  });
});

describe("managing it", () => {
  it("switches it off and on", async () => {
    serve();
    renderPage("developer");
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Switch off" }));
    expect(await screen.findByText("None while it is switched off.")).toBeInTheDocument();
    expect(screen.getByText("Off")).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Switch on" }));
    expect(await screen.findByText("On")).toBeInTheDocument();
    expect(callsTo("POST", `${SCH}/disable`)).toHaveLength(1);
    expect(callsTo("POST", `${SCH}/enable`)).toHaveLength(1);
  });

  it("edits it, sending only what changed", async () => {
    serve();
    renderPage("owner");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Edit" }));

    expect(screen.getByLabelText("Name")).toHaveValue("Morning report");
    expect(screen.getByLabelText("Cron expression")).toHaveValue("0 9 * * MON-FRI");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Nothing has changed.");
    expect(callsTo("PATCH", SCH)).toHaveLength(0);

    await user.clear(screen.getByLabelText("Name"));
    await user.type(screen.getByLabelText("Name"), "Renamed");
    await user.click(screen.getByRole("button", { name: "Save changes" }));

    expect(await screen.findByRole("heading", { name: "Renamed" })).toBeInTheDocument();
    expect(sent("PATCH", SCH)).toEqual({ name: "Renamed" });
    expect(screen.queryByRole("button", { name: "Save changes" })).not.toBeInTheDocument();
  });

  it("shows why a change was refused and keeps the form open", async () => {
    serve({}, [], {
      [`PATCH ${SCH}`]: apiError(
        422,
        "invalid_schedule",
        "Not a valid cron expression: Bad minute.",
      ),
    });
    renderPage("owner");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Edit" }));
    await user.clear(screen.getByLabelText("Cron expression"));
    await user.type(screen.getByLabelText("Cron expression"), "99 9 * * *");
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(await screen.findAllByText("Not a valid cron expression: Bad minute.")).not.toHaveLength(
      0,
    );
    expect(screen.getByRole("button", { name: "Save changes" })).toBeInTheDocument();
  });

  it("asks before deleting, then returns to the list", async () => {
    serve();
    renderPage("admin");
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Delete" }));
    expect(
      screen.getByText(/Delete this schedule and its history\? Runs it already started are kept/),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Keep it" }));
    expect(callsTo("DELETE", SCH)).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Delete" }));
    await user.click(screen.getByRole("button", { name: "Yes, delete it" }));
    await vi.waitFor(() => expect(router.push).toHaveBeenCalledWith("/orgs/org-1/schedules"));
    expect(callsTo("DELETE", SCH)).toHaveLength(1);
  });

  it("shows why switching on was refused", async () => {
    serve({ enabled: false, next_fire_at: null, next_fire_local: null }, [], {
      [`POST ${SCH}/enable`]: apiError(
        409,
        "deployment_retired",
        "A retired deployment cannot be scheduled.",
      ),
    });
    renderPage("owner");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Switch on" }));
    expect(
      await screen.findByText("A retired deployment cannot be scheduled."),
    ).toBeInTheDocument();
  });
});
