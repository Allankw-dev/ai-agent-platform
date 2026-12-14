import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { afterEach, beforeEach, describe, expect, it, vi } from "vitest";

import { RunDetailPage } from "@/features/runs/run-detail-page";
import type { OrgRole, RunDetail } from "@/lib/api/types";
import { agent, inOrg, version } from "@/test/agents";
import {
  apiError,
  apiFetch,
  apiStream,
  callsTo,
  liveStream,
  routeApi,
  sseFrame,
  unavailableStream,
} from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { nav, resetNavigation, router } from "@/test/next-navigation";
import { renderWithQuery } from "@/test/render";
import { run, runDetail } from "@/test/runs";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const RUN = "/organizations/org-1/runs/run-1";
const renderRun = (role: OrgRole = "developer") => renderWithQuery(inOrg(role, <RunDetailPage />));

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
  apiStream.mockReset();
  apiStream.mockImplementation(unavailableStream); // no live stream unless a test opens one
  nav.params = { orgId: "org-1", runId: "run-1" };
});
afterEach(() => vi.useRealTimers());

describe("RunDetailPage", () => {
  it("shows a finished run: who ran, the message, the answer, usage and steps", async () => {
    routeApi({ [`GET ${RUN}`]: runDetail() });
    renderRun();
    const heading = await screen.findByRole("heading", { name: /Run of/ });
    expect(within(heading).getByRole("link", { name: "Business helper" })).toHaveAttribute(
      "href",
      "/orgs/org-1/agents/agent-1",
    );
    expect(within(heading.parentElement as HTMLElement).getByText("Succeeded")).toBeInTheDocument();
    expect(screen.getByText(/Version 2 · started/)).toBeInTheDocument();
    expect(screen.getByText("What is 16% VAT on KES 12,500?")).toBeInTheDocument();
    expect(screen.getByText("VAT is KES 2,000, so the total is KES 14,500.")).toBeInTheDocument();
    expect(screen.getByText("700")).toBeInTheDocument();
    expect(screen.getByText("150")).toBeInTheDocument();
    expect(screen.getByText("Not estimated")).toBeInTheDocument();
    expect(screen.getByText("3.0 s")).toBeInTheDocument();
    expect(screen.getByText("Steps (3)")).toBeInTheDocument();
    expect(screen.getByText("Asked to use: utility_calculate")).toBeInTheDocument();
  });

  it("shows the estimated cost when the server could price it", async () => {
    routeApi({ [`GET ${RUN}`]: runDetail({ cost_usd: 0.0123 }) });
    renderRun();
    expect(await screen.findByText("$0.01")).toBeInTheDocument();
  });

  it("explains a failure and keeps the agent's last reply", async () => {
    routeApi({
      [`GET ${RUN}`]: runDetail({
        status: "failed",
        error: "Stopped: the agent reached its limit of 2 model calls.",
        output: { text: "Partial answer so far" },
      }),
    });
    renderRun();
    expect(
      await screen.findByText("Stopped: the agent reached its limit of 2 model calls."),
    ).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
    expect(screen.getByText("The agent's last reply:")).toBeInTheDocument();
    expect(screen.getByText("Partial answer so far")).toBeInTheDocument();
  });

  it("says when a run was cancelled", async () => {
    routeApi({ [`GET ${RUN}`]: runDetail({ status: "cancelled", output: null, steps: [] }) });
    renderRun();
    expect(
      await screen.findByText("This run was cancelled before it finished."),
    ).toBeInTheDocument();
  });

  it.each([
    ["queued", /Waiting for a worker to pick this up/],
    ["running", /The agent is working/],
  ] as const)("a %s run says what is happening", async (status, text) => {
    routeApi({ [`GET ${RUN}`]: runDetail({ status, output: null, steps: [], finished_at: null }) });
    renderRun();
    expect(await screen.findByText(text)).toBeInTheDocument();
    expect(screen.getByText("This page updates by itself.")).toBeInTheDocument();
    expect(screen.getByText("In progress")).toBeInTheDocument();
  });

  it("says plainly that a paused run waits for a person, and what it waits on", async () => {
    routeApi({
      [`GET ${RUN}`]: runDetail({
        status: "awaiting_approval",
        output: null,
        finished_at: null,
        pending_approval: {
          id: "appr-1",
          tool_key: "slack.send_message",
          requested_at: "2026-11-20T09:00:00Z",
          expires_at: "2026-11-21T09:00:00Z",
          seconds_left: 80_000,
        },
      }),
    });
    renderRun();
    expect(
      await screen.findByText(/paused until an owner or admin approves or rejects the action/),
    ).toBeInTheDocument();
    expect(screen.getByText(/slack\.send_message/)).toBeInTheDocument();
    expect(screen.getByText(/The request expires/)).toBeInTheDocument();
    expect(
      screen.getByText(/Waiting for a person to approve or reject an action/),
    ).toBeInTheDocument();
    expect(screen.queryByText("The agent is working")).not.toBeInTheDocument();
    // A waiting run is still in progress: it can be cancelled and the page keeps updating.
    expect(screen.getByRole("button", { name: "Cancel run" })).toBeInTheDocument();
    expect(screen.getByText("This page updates by itself.")).toBeInTheDocument();
  });

  describe("the link from a waiting run to its approval", () => {
    const waiting = () =>
      runDetail({
        status: "awaiting_approval",
        output: null,
        finished_at: null,
        pending_approval: {
          id: "appr-1",
          tool_key: "slack.send_message",
          requested_at: "2026-11-20T09:00:00Z",
          expires_at: "2026-11-21T09:00:00Z",
          seconds_left: 80_000,
        },
      });

    it.each([
      ["owner", "Review and decide"],
      ["admin", "Review and decide"],
      ["developer", "View the request"],
    ] as const)("sends a %s to the request", async (role, label) => {
      routeApi({ [`GET ${RUN}`]: waiting() });
      renderRun(role);
      const link = await screen.findByRole("link", { name: label });
      expect(link).toHaveAttribute("href", expect.stringMatching(/\/approvals\/appr-1$/));
    });

    it("offers a member no link, since members cannot see approvals", async () => {
      routeApi({ [`GET ${RUN}`]: waiting() });
      renderRun("member");
      await screen.findByText(/paused until an owner or admin approves/);
      expect(screen.queryByRole("link", { name: /Review and decide|View the request/ })).toBeNull();
    });

    it("has no link when the run is not waiting", async () => {
      routeApi({ [`GET ${RUN}`]: runDetail({ status: "succeeded" }) });
      renderRun("owner");
      await screen.findByRole("button", { name: "Run again" });
      expect(screen.queryByRole("link", { name: /Review and decide/ })).toBeNull();
    });
  });

  it("warns when a queued run has been waiting a long time, and not before", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    const queued = runDetail({
      status: "queued",
      output: null,
      steps: [],
      started_at: null,
      finished_at: null,
      created_at: "2026-11-13T09:00:00Z",
    });
    routeApi({ [`GET ${RUN}`]: queued });

    vi.setSystemTime(new Date("2026-11-13T09:00:30Z"));
    const first = renderRun();
    await screen.findByText(/Waiting for a worker to pick this up/);
    expect(screen.queryByText(/background worker may be stopped or busy/)).not.toBeInTheDocument();
    first.unmount();

    vi.setSystemTime(new Date("2026-11-13T09:05:00Z"));
    renderRun();
    expect(
      await screen.findByText(
        /This run has been waiting for 5 minutes\. The background worker may be stopped or busy/,
      ),
    ).toBeInTheDocument();
  });

  it("updates by itself until the run has finished, then stops asking", async () => {
    vi.useFakeTimers({ shouldAdvanceTime: true });
    let calls = 0;
    routeApi({
      [`GET ${RUN}`]: () => {
        calls += 1;
        return calls < 3
          ? runDetail({ status: "running", output: null, steps: [], finished_at: null })
          : runDetail();
      },
    });
    renderRun();
    expect(await screen.findByText(/The agent is working/)).toBeInTheDocument();
    await vi.advanceTimersByTimeAsync(4_300);
    expect(
      await screen.findByText("VAT is KES 2,000, so the total is KES 14,500."),
    ).toBeInTheDocument();
    expect(screen.queryByText(/The agent is working/)).not.toBeInTheDocument();
    expect(calls).toBe(3);
    await vi.advanceTimersByTimeAsync(20_000);
    expect(calls).toBe(3);
  });

  describe("recovery", () => {
    it("says so when the run was taken over after its worker stopped", async () => {
      routeApi({ [`GET ${RUN}`]: runDetail({ attempt: 2 }) });
      renderRun();
      const note = await screen.findByRole("note");
      expect(note).toHaveTextContent("picked up again after the worker running it stopped");
      expect(note).toHaveTextContent("attempt 2");
    });

    it("says nothing about it for an ordinary run", async () => {
      routeApi({ [`GET ${RUN}`]: runDetail() });
      renderRun();
      await screen.findByRole("button", { name: "Run again" });
      expect(screen.queryByRole("note")).not.toBeInTheDocument();
    });
  });

  describe("live updates", () => {
    const working = () =>
      runDetail({ status: "running", output: null, steps: [], finished_at: null });
    const STREAM = "/organizations/org-1/runs/run-1/events/stream";

    it("follows a run that is still going, and only that", async () => {
      routeApi({ [`GET ${RUN}`]: runDetail() });
      renderRun();
      await screen.findByRole("button", { name: "Run again" });
      expect(apiStream).not.toHaveBeenCalled();

      apiFetch.mockReset();
      routeApi({ [`GET ${RUN}`]: working() });
      renderRun();
      await waitFor(() => expect(apiStream).toHaveBeenCalledTimes(1));
      expect(apiStream).toHaveBeenCalledWith(
        STREAM,
        expect.objectContaining({ query: { after: 0 } }),
      );
    });

    it("updates the moment the stream reports a change, without waiting for the next check", async () => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
      const stream = { current: liveStream() };
      apiStream.mockImplementation(async (_path, options) => {
        stream.current = liveStream(options.signal);
        return stream.current.response;
      });
      let calls = 0;
      routeApi({ [`GET ${RUN}`]: () => (++calls === 1 ? working() : runDetail()) });
      renderRun();
      expect(await screen.findByText(/The agent is working/)).toBeInTheDocument();
      await waitFor(() => expect(apiStream).toHaveBeenCalled());

      stream.current.send(sseFrame(5, "run.finished", { status: "succeeded" }));
      expect(
        await screen.findByText("VAT is KES 2,000, so the total is KES 14,500."),
      ).toBeInTheDocument();
      expect(calls).toBe(2); // one refresh for the event, well before the 2-second check
    });

    it("refreshes once for a burst of events", async () => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
      const stream = { current: liveStream() };
      apiStream.mockImplementation(async (_path, options) => {
        stream.current = liveStream(options.signal);
        return stream.current.response;
      });
      routeApi({ [`GET ${RUN}`]: working() });
      renderRun();
      await screen.findByText(/The agent is working/);
      await waitFor(() => expect(apiStream).toHaveBeenCalled());

      stream.current.send(
        sseFrame(2, "step.started") + sseFrame(3, "step.finished") + sseFrame(4, "step.started"),
      );
      await vi.advanceTimersByTimeAsync(500);
      expect(callsTo("GET", RUN)).toHaveLength(2);
    });

    it("checks only occasionally while the stream is connected", async () => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
      apiStream.mockImplementation(async (_path, options) => liveStream(options.signal).response);
      routeApi({ [`GET ${RUN}`]: working() });
      renderRun();
      await screen.findByText(/The agent is working/);
      await waitFor(() => expect(apiStream).toHaveBeenCalled());

      await vi.advanceTimersByTimeAsync(10_000);
      expect(callsTo("GET", RUN)).toHaveLength(1); // not every 2 seconds
      await vi.advanceTimersByTimeAsync(25_000);
      expect(callsTo("GET", RUN)).toHaveLength(2); // a slow safety check
    });

    it("keeps checking every couple of seconds when no stream can be opened", async () => {
      vi.useFakeTimers({ shouldAdvanceTime: true });
      apiStream.mockRejectedValue(apiError(404, "run_not_found", "Run not found."));
      routeApi({ [`GET ${RUN}`]: working() });
      renderRun();
      await screen.findByText(/The agent is working/);
      await vi.advanceTimersByTimeAsync(4_300);
      expect(callsTo("GET", RUN).length).toBeGreaterThanOrEqual(3);
    });

    it("stops following when the page is left", async () => {
      let signal: AbortSignal | undefined;
      apiStream.mockImplementation(async (_path, options) => {
        signal = options.signal;
        return liveStream(options.signal).response;
      });
      routeApi({ [`GET ${RUN}`]: working() });
      const view = renderRun();
      await waitFor(() => expect(signal).toBeDefined());
      expect(signal?.aborted).toBe(false);
      view.unmount();
      expect(signal?.aborted).toBe(true);
    });
  });

  it("lets a manager cancel a run that is still going", async () => {
    routeApi({
      [`GET ${RUN}`]: runDetail({ status: "running", output: null, steps: [], finished_at: null }),
      [`POST ${RUN}/cancel`]: run({ status: "cancelled" }),
    });
    renderRun("developer");
    await userEvent.setup().click(await screen.findByRole("button", { name: "Cancel run" }));
    await waitFor(() => expect(callsTo("POST", `${RUN}/cancel`)).toHaveLength(1));
    expect(screen.queryByRole("button", { name: "Run again" })).not.toBeInTheDocument();
  });

  it("shows why a cancel was refused", async () => {
    routeApi({
      [`GET ${RUN}`]: runDetail({ status: "running", output: null, steps: [], finished_at: null }),
      [`POST ${RUN}/cancel`]: apiError(
        409,
        "run_not_cancellable",
        "This run has already finished.",
      ),
    });
    renderRun();
    await userEvent.setup().click(await screen.findByRole("button", { name: "Cancel run" }));
    expect(await screen.findByText("This run has already finished.")).toBeInTheDocument();
  });

  it("starts the same message again and opens the new run", async () => {
    routeApi({
      [`GET ${RUN}`]: runDetail(),
      "POST /organizations/org-1/agents/agent-1/runs": run({ id: "run-2", status: "queued" }),
    });
    renderRun();
    expect(screen.queryByRole("button", { name: "Cancel run" })).not.toBeInTheDocument();
    await userEvent.setup().click(await screen.findByRole("button", { name: "Run again" }));
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/orgs/org-1/runs/run-2"));
    const [, options] = callsTo("POST", "/organizations/org-1/agents/agent-1/runs")[0];
    expect(options).toMatchObject({ body: { message: "What is 16% VAT on KES 12,500?" } });
    expect((options as { headers: Record<string, string> }).headers["Idempotency-Key"]).toEqual(
      expect.any(String),
    );
  });

  describe("running again after an action was carried out", () => {
    const RUNS = "/organizations/org-1/agents/agent-1/runs";

    it("asks first, because the action could happen twice", async () => {
      routeApi({
        [`GET ${RUN}`]: runDetail({ may_have_acted: true }),
        [`POST ${RUNS}`]: run({ id: "run-2", status: "queued" }),
      });
      renderRun();
      const user = userEvent.setup();
      await user.click(await screen.findByRole("button", { name: "Run again" }));
      expect(screen.getByText(/could do it a second time/)).toBeInTheDocument();
      expect(callsTo("POST", RUNS)).toHaveLength(0);
      await user.click(screen.getByRole("button", { name: "Cancel" }));
      expect(screen.queryByText(/could do it a second time/)).not.toBeInTheDocument();

      await user.click(screen.getByRole("button", { name: "Run again" }));
      await user.click(screen.getByRole("button", { name: "Run again anyway" }));
      await waitFor(() => expect(router.push).toHaveBeenCalledWith("/orgs/org-1/runs/run-2"));
    });
  });

  describe("when the model was overloaded", () => {
    const AGENT = "/organizations/org-1/agents/agent-1";
    const MODELS = "GET /organizations/org-1/integrations/ai-1/models";
    const choice = (id: string, recommended = false) => ({
      id,
      name: id,
      recommended,
      preview: false,
    });
    const used = version(2, { uses_connection: true, connection_id: "ai-1", model: "busy-model" });
    const overloaded = (more: Partial<RunDetail> = {}) =>
      runDetail({
        status: "failed",
        output: null,
        error: "The model 'busy-model' is overloaded right now (HTTP 503).",
        error_code: "model_overloaded",
        ...more,
      });
    const routes = (detail: RunDetail, current = used) => ({
      [`GET ${RUN}`]: detail,
      [`GET ${AGENT}`]: agent({ current_version: current }),
      [MODELS]: { models: [choice("busy-model", true), choice("calm", true), choice("other")] },
      [`POST ${AGENT}/versions`]: version(3, { model: "calm" }),
      [`POST ${AGENT}/runs`]: run({ id: "run-2", status: "queued" }),
    });

    it("switches the model in a new version and runs the same message", async () => {
      routeApi(routes(overloaded()));
      renderRun();
      const select = await screen.findByLabelText("Use this model instead");
      await waitFor(() => expect(select).toHaveValue("calm"));
      const names = within(select)
        .getAllByRole("option")
        .map((option) => option.textContent);
      expect(names).toEqual(["calm (recommended)", "other"]); // not the one that failed
      const user = userEvent.setup();
      await user.click(screen.getByRole("button", { name: "Switch model and run again" }));
      await waitFor(() => expect(router.push).toHaveBeenCalledWith("/orgs/org-1/runs/run-2"));

      const [, saved] = callsTo("POST", `${AGENT}/versions`)[0] as [string, { body: unknown }];
      expect(saved.body).toMatchObject({
        config: {
          model: "calm",
          connection_id: "ai-1",
          system_instructions: "You help with maths.",
        },
        change_note: "Switched from busy-model, which was overloaded",
      });
      const [, started] = callsTo("POST", `${AGENT}/runs`)[0] as [string, { body: unknown }];
      expect(started.body).toEqual({ message: "What is 16% VAT on KES 12,500?" });
    });

    it("saves no second version when only starting the run failed", async () => {
      routeApi({
        ...routes(overloaded()),
        [`POST ${AGENT}/runs`]: apiError(409, "x", "Too many runs."),
      });
      renderRun();
      const user = userEvent.setup();
      const button = await screen.findByRole("button", { name: "Switch model and run again" });
      await waitFor(() => expect(button).toBeEnabled());
      await user.click(button);
      expect(await screen.findByText("Too many runs.")).toBeInTheDocument();
      await user.click(screen.getByRole("button", { name: "Switch model and run again" }));
      await waitFor(() => expect(callsTo("POST", `${AGENT}/runs`)).toHaveLength(2));
      expect(callsTo("POST", `${AGENT}/versions`)).toHaveLength(1);
    });

    it("asks first when the run had already carried out an action", async () => {
      routeApi(routes(overloaded({ may_have_acted: true })));
      renderRun();
      const user = userEvent.setup();
      const button = await screen.findByRole("button", { name: "Switch model and run again" });
      await waitFor(() => expect(button).toBeEnabled());
      await user.click(button);
      expect(callsTo("POST", `${AGENT}/versions`)).toHaveLength(0);
      await user.click(screen.getByRole("button", { name: "Switch and run anyway" }));
      await waitFor(() => expect(router.push).toHaveBeenCalledWith("/orgs/org-1/runs/run-2"));
    });

    it("does not offer it when the agent has changed since", async () => {
      routeApi(routes(overloaded(), version(5, { model: "newer" })));
      renderRun();
      expect(await screen.findByText(/has changed since this run/)).toBeInTheDocument();
      expect(screen.queryByLabelText("Use this model instead")).not.toBeInTheDocument();
    });

    it.each([
      [
        "a run of a deployment, whose version is fixed",
        overloaded({ deployment_id: "dep-1" }),
        "developer",
      ],
      ["another kind of failure", overloaded({ error_code: null }), "developer"],
      ["a member", overloaded(), "member"],
    ] as const)("does not offer it for %s", async (_name, detail, role) => {
      routeApi(routes(detail));
      renderRun(role);
      expect(await screen.findByText(/is overloaded right now/)).toBeInTheDocument();
      expect(screen.queryByText("Try another model")).not.toBeInTheDocument();
      expect(callsTo("GET", AGENT)).toHaveLength(0);
    });
  });

  it("shows why Run again was refused", async () => {
    routeApi({
      [`GET ${RUN}`]: runDetail(),
      "POST /organizations/org-1/agents/agent-1/runs": apiError(
        409,
        "agent_not_runnable",
        "Only draft or active agents can be run.",
      ),
    });
    renderRun();
    await userEvent.setup().click(await screen.findByRole("button", { name: "Run again" }));
    expect(await screen.findByText("Only draft or active agents can be run.")).toBeInTheDocument();
    expect(router.push).not.toHaveBeenCalled();
  });

  it("lets members watch but not control a run", async () => {
    routeApi({ [`GET ${RUN}`]: runDetail() });
    renderRun("member");
    await screen.findByText("Steps (3)");
    expect(screen.queryByRole("button", { name: "Run again" })).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Cancel run" })).not.toBeInTheDocument();
    expect(screen.getByText("Steps (3)")).toBeInTheDocument();
  });

  it("members cannot cancel an active run either", async () => {
    routeApi({
      [`GET ${RUN}`]: runDetail({ status: "running", output: null, steps: [], finished_at: null }),
    });
    renderRun("member");
    await screen.findByText(/The agent is working/);
    expect(screen.queryByRole("button", { name: "Cancel run" })).not.toBeInTheDocument();
  });

  it("shows a not-found page for a run that is not in this organization", async () => {
    routeApi({ [`GET ${RUN}`]: apiError(404, "run_not_found", "Run not found.") });
    renderRun();
    expect(await screen.findByText("Run not found")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to runs" })).toHaveAttribute(
      "href",
      "/orgs/org-1/runs",
    );
  });

  it("shows other errors as they are", async () => {
    routeApi({ [`GET ${RUN}`]: apiError(500, "boom", "The server had a problem.") });
    renderRun();
    expect(await screen.findByText("The server had a problem.")).toBeInTheDocument();
  });
});
