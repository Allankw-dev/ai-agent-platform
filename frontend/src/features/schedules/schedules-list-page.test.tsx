import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { SchedulesListPage } from "@/features/schedules/schedules-list-page";
import type { OrgRole } from "@/lib/api/types";
import { formatDateTime, formatDateTimeInZone } from "@/lib/format";
import { inOrg, pageOf } from "@/test/agents";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { deployment } from "@/test/deployments";
import { nav, resetNavigation, router } from "@/test/next-navigation";
import { renderWithQuery } from "@/test/render";
import { preview, schedule } from "@/test/schedules";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const LIST = "GET /organizations/org-1/schedules";
const CREATE = "POST /organizations/org-1/schedules";
const PREVIEW = "GET /organizations/org-1/schedules/preview";
const DEPLOYMENTS = "GET /organizations/org-1/deployments";

const renderPage = (role: OrgRole) => renderWithQuery(inOrg(role, <SchedulesListPage />));

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
  nav.params = { orgId: "org-1" };
});

describe("the list", () => {
  it("shows each schedule with when it runs next on both clocks, and how it last went", async () => {
    routeApi({
      [LIST]: pageOf([
        schedule({
          last_fire: { scheduled_for: "2026-12-04T06:00:00Z", outcome: "started", reason: null },
        }),
        schedule({
          id: "sch-2",
          name: "Nightly",
          enabled: false,
          next_fire_at: null,
          next_fire_local: null,
          last_fire: {
            scheduled_for: "2026-12-04T21:00:00Z",
            outcome: "skipped",
            reason: "org_runs_stopped",
          },
        }),
      ]),
    });
    renderPage("member");

    const first = (await screen.findByRole("link", { name: /Morning report/ })).closest("li")!;
    expect(first.querySelector("a")).toHaveAttribute("href", "/orgs/org-1/schedules/sch-1");
    expect(within(first).getByText(/0 9 \* \* MON-FRI/)).toBeInTheDocument();
    expect(within(first).getByText(/Math helper \(production\)/)).toBeInTheDocument();
    expect(within(first).getByText(/Next Dec 7, 2026, 9:00 AM/)).toBeInTheDocument(); // Nairobi's clock
    expect(
      within(first).getByText((text) =>
        text.includes(`${formatDateTime("2026-12-07T06:00:00Z")} your time`),
      ),
    ).toBeInTheDocument();
    expect(within(first).getByText("Started")).toBeInTheDocument();
    expect(within(first).getByText("On")).toBeInTheDocument();

    const second = screen.getByRole("link", { name: /Nightly/ }).closest("li")!;
    expect(within(second).getByText("Switched off")).toBeInTheDocument();
    expect(within(second).getByText("Skipped")).toBeInTheDocument();
    expect(within(second).getByText("Off")).toBeInTheDocument();
    expect(formatDateTimeInZone("2026-12-07T06:00:00Z", "Africa/Nairobi")).toBe(
      "Dec 7, 2026, 9:00 AM",
    );
  });

  it("explains an empty list differently to people who can and cannot create schedules", async () => {
    routeApi({ [LIST]: pageOf([]) });
    const { unmount } = renderPage("developer");
    expect(await screen.findByText("No schedules yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New schedule" })).toBeInTheDocument();
    unmount();

    renderPage("member");
    expect(
      await screen.findByText(/Owners, admins and developers can create schedules/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "New schedule" })).not.toBeInTheDocument();
  });

  it("asks for more when there is more than one page", async () => {
    routeApi({ [LIST]: pageOf([schedule()], 45) });
    renderPage("owner");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Show more" }));
    await vi.waitFor(() =>
      expect(
        callsTo("GET", "/organizations/org-1/schedules").some(
          ([, options]) => (options as { query?: { limit?: number } }).query?.limit === 40,
        ),
      ).toBe(true),
    );
  });
});

describe("creating a schedule", () => {
  function open(overrides: Record<string, unknown> = {}) {
    routeApi({
      [LIST]: pageOf([]),
      [DEPLOYMENTS]: pageOf([
        deployment(),
        deployment({ id: "dep-9", name: "Retired one", slug: "old", status: "retired" }),
      ]),
      [PREVIEW]: preview(),
      ...overrides,
    });
    renderPage("developer");
  }

  async function openForm() {
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "New schedule" }));
    await screen.findByRole("option", { name: /Math helper \(production\)/ });
    return user;
  }

  it("offers only deployments that can still run", async () => {
    open();
    await openForm();
    const select = screen.getByLabelText("Deployment");
    expect(within(select).getByRole("option", { name: /Math helper/ })).toBeInTheDocument();
    expect(within(select).queryByRole("option", { name: /Retired one/ })).not.toBeInTheDocument();
  });

  it("shows the next runs on both clocks as the expression is typed", async () => {
    open();
    await openForm();
    // Each row shows the moment on the schedule's clock and on the viewer's, whatever that is.
    const rows = await screen.findAllByRole("listitem", {}, { timeout: 3000 });
    expect(rows).toHaveLength(2);
    expect(rows[0]).toHaveTextContent("Dec 7, 2026, 9:00 AM (Africa/Nairobi)");
    expect(rows[0]).toHaveTextContent(`${formatDateTime("2026-12-07T06:00:00Z")} your time`);
    expect(rows[1]).toHaveTextContent("Dec 8, 2026, 9:00 AM (Africa/Nairobi)");
    expect(callsTo("GET", "/organizations/org-1/schedules/preview").length).toBeGreaterThan(0);
  });

  it("explains why an expression is not valid, in the server's words", async () => {
    open({ [PREVIEW]: apiError(422, "invalid_schedule", "A cron expression has five fields.") });
    const user = await openForm();
    await user.clear(screen.getByLabelText("Cron expression"));
    await user.type(screen.getByLabelText("Cron expression"), "* * *");
    expect(
      await screen.findByText("A cron expression has five fields.", {}, { timeout: 3000 }),
    ).toBeInTheDocument();
  });

  it("checks the form before sending anything", async () => {
    open();
    const user = await openForm();
    const submit = () => user.click(screen.getByRole("button", { name: "Create schedule" }));
    const alert = () => screen.getByRole("alert");

    await submit();
    expect(alert()).toHaveTextContent("Choose the deployment to run.");
    await user.selectOptions(screen.getByLabelText("Deployment"), "dep-1");
    await submit();
    expect(alert()).toHaveTextContent("Give the schedule a name.");
    await user.type(screen.getByLabelText("Name"), "Report");
    await user.clear(screen.getByLabelText("Cron expression"));
    await submit();
    expect(alert()).toHaveTextContent("Write a cron expression");
    await user.type(screen.getByLabelText("Cron expression"), "0 9 * * *");
    await user.clear(screen.getByLabelText("Time zone"));
    await submit();
    expect(alert()).toHaveTextContent("Choose a time zone");
    await user.type(screen.getByLabelText("Time zone"), "Africa/Nairobi");
    await submit();
    expect(alert()).toHaveTextContent("Write what the agent should be asked");

    expect(callsTo("POST", "/organizations/org-1/schedules")).toHaveLength(0);
  });

  it("creates the schedule and opens it", async () => {
    open({ [CREATE]: schedule({ id: "sch-new" }) });
    const user = await openForm();
    await user.selectOptions(screen.getByLabelText("Deployment"), "dep-1");
    await user.type(screen.getByLabelText("Name"), "  Report  ");
    await user.clear(screen.getByLabelText("Cron expression"));
    await user.type(screen.getByLabelText("Cron expression"), "0 9 * * *");
    await user.clear(screen.getByLabelText("Time zone"));
    await user.type(screen.getByLabelText("Time zone"), "Africa/Nairobi");
    await user.type(screen.getByLabelText("What to ask the agent"), "Summarize.");
    await user.selectOptions(screen.getByLabelText("If runs are missed"), "run_once");
    await user.click(screen.getByRole("button", { name: "Create schedule" }));

    await vi.waitFor(() =>
      expect(router.push).toHaveBeenCalledWith("/orgs/org-1/schedules/sch-new"),
    );
    const [[, options]] = callsTo("POST", "/organizations/org-1/schedules");
    expect((options as { body: unknown }).body).toEqual({
      deployment_id: "dep-1",
      name: "Report",
      cron: "0 9 * * *",
      timezone: "Africa/Nairobi",
      message: "Summarize.",
      catch_up: "run_once",
      enabled: true,
    });
  });

  it("shows why creating failed and keeps the form", async () => {
    open({
      [CREATE]: apiError(
        422,
        "schedule_too_frequent",
        "A schedule must wait at least 5 minutes between runs.",
      ),
    });
    const user = await openForm();
    await user.selectOptions(screen.getByLabelText("Deployment"), "dep-1");
    await user.type(screen.getByLabelText("Name"), "Fast");
    await user.type(screen.getByLabelText("What to ask the agent"), "Go.");
    await user.click(screen.getByRole("button", { name: "Create schedule" }));
    expect(
      await screen.findByText("A schedule must wait at least 5 minutes between runs."),
    ).toBeInTheDocument();
    expect(router.push).not.toHaveBeenCalled();
    expect(screen.getByRole("button", { name: "Create schedule" })).toBeInTheDocument();
  });
});
