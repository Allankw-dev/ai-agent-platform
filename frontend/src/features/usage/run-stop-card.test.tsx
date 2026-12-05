import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { RunStopCard } from "@/features/usage/run-stop-card";
import type { RunControl, RunStop } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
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

const STATE = "GET /organizations/org-1/run-controls";
const STOP = "POST /organizations/org-1/run-controls/stop";
const RESUME = "POST /organizations/org-1/run-controls/resume";
const STOP_PATH = "/organizations/org-1/run-controls/stop";
const RESUME_PATH = "/organizations/org-1/run-controls/resume";

const running: RunControl = {
  stopped: false,
  stopped_at: null,
  stopped_by_id: null,
  stopped_by_name: null,
};
const stopped: RunControl = {
  stopped: true,
  stopped_at: "2026-12-02T10:30:00Z",
  stopped_by_id: "u-1",
  stopped_by_name: "Wanjiru",
};
const stoppedResult = (cancelled_runs: number): RunStop => ({ ...stopped, cancelled_runs });

/**
 * Plays the server: the state is read back after every change, so stopping or resuming is followed
 * by a refetch that reports the new state, as the real API does.
 */
function serve(
  initial: RunControl,
  outcomes: { stop?: RunStop | Error; resume?: RunControl | Error } = {},
) {
  let current = initial;
  routeApi({
    [STATE]: () => current,
    [STOP]: () => {
      const outcome = outcomes.stop ?? stoppedResult(0);
      if (!(outcome instanceof Error)) current = outcome;
      return outcome;
    },
    [RESUME]: () => {
      const outcome = outcomes.resume ?? running;
      if (!(outcome instanceof Error)) current = outcome;
      return outcome;
    },
  });
}

beforeEach(() => {
  resetAuth();
  apiFetch.mockReset();
});

describe("stopping", () => {
  it("asks before it stops anything, and can be backed out of", async () => {
    serve(running);
    renderWithQuery(<RunStopCard orgId="org-1" />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Stop all runs" }));
    expect(screen.getByText(/Stop every run in this organization now\?/)).toBeInTheDocument();
    expect(callsTo("POST", STOP_PATH)).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Keep runs going" }));
    expect(screen.getByRole("button", { name: "Stop all runs" })).toBeInTheDocument();
    expect(callsTo("POST", STOP_PATH)).toHaveLength(0);
  });

  it("stops once confirmed, says how many runs it cancelled, and shows the stopped state", async () => {
    serve(running, { stop: stoppedResult(3) });
    renderWithQuery(<RunStopCard orgId="org-1" />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Stop all runs" }));
    await user.click(screen.getByRole("button", { name: "Yes, stop all runs" }));

    expect(await screen.findByRole("heading", { name: "Runs are stopped" })).toBeInTheDocument();
    expect(screen.getByRole("status")).toHaveTextContent("Stopped. 3 runs were cancelled.");
    expect(callsTo("POST", STOP_PATH)).toHaveLength(1);
    expect(screen.getByRole("button", { name: "Resume runs" })).toBeInTheDocument();
  });

  it("says 1 run was cancelled in the singular", async () => {
    serve(running, { stop: stoppedResult(1) });
    renderWithQuery(<RunStopCard orgId="org-1" />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Stop all runs" }));
    await user.click(screen.getByRole("button", { name: "Yes, stop all runs" }));
    expect(await screen.findByRole("status")).toHaveTextContent("Stopped. 1 run was cancelled.");
  });

  it("shows why it failed and lets the person try again", async () => {
    serve(running, { stop: apiError(503, "service_unavailable", "The service is unavailable.") });
    renderWithQuery(<RunStopCard orgId="org-1" />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Stop all runs" }));
    await user.click(screen.getByRole("button", { name: "Yes, stop all runs" }));

    expect(await screen.findByText("The service is unavailable.")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Yes, stop all runs" })).toBeEnabled();
  });

  it("still offers the stop when the current state cannot be loaded", async () => {
    routeApi({ [STATE]: apiError(500, "internal_error", "Something went wrong.") });
    renderWithQuery(<RunStopCard orgId="org-1" />);
    expect(await screen.findByRole("button", { name: "Stop all runs" })).toBeEnabled();
  });
});

describe("resuming", () => {
  it("shows who stopped the runs and when, and what resuming does and does not do", async () => {
    serve(stopped);
    renderWithQuery(<RunStopCard orgId="org-1" />);

    expect(await screen.findByRole("heading", { name: "Runs are stopped" })).toBeInTheDocument();
    // The date is shown in the viewer's time zone, so expect what the app itself would print.
    expect(
      screen.getByText(
        (text) =>
          text.includes("Wanjiru stopped every run in this organization on") &&
          text.includes(formatDateTime(stopped.stopped_at!)),
      ),
    ).toBeInTheDocument();
    expect(screen.getByText(/Runs that were cancelled stay cancelled/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Stop all runs" })).not.toBeInTheDocument();
  });

  it("lets runs start again and goes back to the emergency stop", async () => {
    serve(stopped);
    renderWithQuery(<RunStopCard orgId="org-1" />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Resume runs" }));

    expect(await screen.findByRole("heading", { name: "Emergency stop" })).toBeInTheDocument();
    expect(callsTo("POST", RESUME_PATH)).toHaveLength(1);
  });

  it("shows why resuming failed", async () => {
    serve(stopped, { resume: apiError(403, "forbidden", "Your role does not allow this action.") });
    renderWithQuery(<RunStopCard orgId="org-1" />);
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Resume runs" }));
    expect(await screen.findByText("Your role does not allow this action.")).toBeInTheDocument();
  });
});
