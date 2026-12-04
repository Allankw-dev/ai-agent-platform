import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DeploymentDetailPage } from "@/features/deployments/deployment-detail-page";
import type { Deployment, OrgRole, Release } from "@/lib/api/types";
import { inOrg, pageOf, summary, version } from "@/test/agents";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { deployment, release } from "@/test/deployments";
import { nav, resetNavigation, router } from "@/test/next-navigation";
import { run } from "@/test/runs";
import { renderWithQuery } from "@/test/render";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const DEP = "/organizations/org-1/deployments/dep-1";
const AGENT_VERSIONS = "/organizations/org-1/agents/agent-1/versions";

const HISTORY: Release[] = [
  release(2, { is_current: true, note: "Fixed the rounding" }),
  release(1, { agent_version: 1, agent_version_id: "ver-1" }),
];

/**
 * Plays the server for one deployment: changes made through the page are reflected when it is
 * fetched again, as the real API does.
 */
function serve(
  start: Partial<Deployment> = {},
  history: Release[] = HISTORY,
  extra: Record<string, unknown> = {},
) {
  let current = deployment(start);
  const state = (status: Deployment["status"]) => () => (current = { ...current, status });
  routeApi({
    [`GET ${DEP}`]: () => current,
    [`GET ${DEP}/releases`]: () => pageOf(history),
    [`GET ${AGENT_VERSIONS}`]: pageOf([2, 1, 3].map((n) => summary(version(n)))),
    [`POST ${DEP}/pause`]: state("paused"),
    [`POST ${DEP}/resume`]: state("active"),
    [`POST ${DEP}/retire`]: state("retired"),
    [`POST ${DEP}/releases`]: () => (current = { ...current, version: 3, version_id: "ver-3" }),
    [`POST ${DEP}/rollback`]: () => (current = { ...current, version: 1, version_id: "ver-1" }),
    ...extra,
  });
}

const renderPage = (role: OrgRole) => renderWithQuery(inOrg(role, <DeploymentDetailPage />));
const body = (path: string) =>
  callsTo("POST", path)[0][1] as { body?: unknown; headers?: Record<string, string> };

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
  nav.params = { orgId: "org-1", deploymentId: "dep-1" };
});

describe("DeploymentDetailPage", () => {
  it("shows what the deployment runs, its agent, and the whole release history", async () => {
    serve();
    renderPage("owner");

    expect(
      await screen.findByRole("heading", { name: "Math helper (production)" }),
    ).toBeInTheDocument();
    expect(screen.getByText("Active")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Math helper" })).toHaveAttribute(
      "href",
      "/orgs/org-1/agents/agent-1",
    );
    expect(screen.getByText(/runs version 2, released/)).toBeInTheDocument();

    const history = (await screen.findByText("Release history")).closest("div")!.parentElement!;
    const newest = (await within(history).findByText(/Release 2: version 2/)).closest("li")!;
    expect(within(newest).getByText("Current")).toBeInTheDocument();
    expect(within(newest).getByText("Fixed the rounding")).toBeInTheDocument();
    expect(within(history).getByText(/Release 1: version 1/)).toBeInTheDocument();
  });

  it("labels a rollback in the history", async () => {
    serve({}, [release(3, { action: "rollback", is_current: true }), release(2), release(1)]);
    renderPage("owner");
    expect(await screen.findByText(/Rolled back by Wanjiru/)).toBeInTheDocument();
  });

  it("lets members look but not change or run anything", async () => {
    serve();
    renderPage("member");
    await screen.findByRole("heading", { name: "Math helper (production)" });

    expect(screen.queryByText("State")).not.toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Pause" })).not.toBeInTheDocument();
    expect(screen.queryByText("Version to publish")).not.toBeInTheDocument();
    expect(
      screen.getByText(/Only owners, admins and developers can start runs/),
    ).toBeInTheDocument();
    expect(await screen.findByText("Release history")).toBeInTheDocument();
  });

  it("says when the deployment does not exist", async () => {
    routeApi({
      [`GET ${DEP}`]: apiError(404, "deployment_not_found", "Deployment not found."),
    });
    renderPage("owner");
    expect(await screen.findByText("Deployment not found")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to deployments" })).toHaveAttribute(
      "href",
      "/orgs/org-1/deployments",
    );
  });
});

describe("pausing, resuming and retiring", () => {
  it("pauses, shows that no run can start, and resumes", async () => {
    serve();
    renderPage("developer");
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Pause" }));
    expect(await screen.findByText(/Paused: no new run can start/)).toBeInTheDocument();
    expect(screen.getByText(/This deployment is paused/)).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Run" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Resume" }));
    expect(await screen.findByRole("button", { name: "Pause" })).toBeInTheDocument();
    expect(screen.queryByText(/Paused: no new run/)).not.toBeInTheDocument();
    expect(callsTo("POST", `${DEP}/pause`)).toHaveLength(1);
    expect(callsTo("POST", `${DEP}/resume`)).toHaveLength(1);
  });

  it("asks before retiring, and retiring is final", async () => {
    serve();
    renderPage("admin");
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Retire" }));
    expect(screen.getByText(/Retire this deployment for good/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Keep it" }));
    expect(callsTo("POST", `${DEP}/retire`)).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Retire" }));
    await user.click(screen.getByRole("button", { name: "Yes, retire it" }));

    expect(
      await screen.findByText(/Retired: this deployment can no longer run/),
    ).toBeInTheDocument();
    expect(screen.queryByText("State")).not.toBeInTheDocument();
    expect(screen.queryByText("Version to publish")).not.toBeInTheDocument();
    expect(screen.getByText(/This deployment is retired/)).toBeInTheDocument();
  });

  it("shows why a change was refused", async () => {
    serve({}, HISTORY, {
      [`POST ${DEP}/pause`]: apiError(
        409,
        "invalid_deployment_state",
        "Only an active deployment can be paused.",
      ),
    });
    renderPage("owner");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Pause" }));
    expect(await screen.findByText("Only an active deployment can be paused.")).toBeInTheDocument();
  });
});

describe("releasing", () => {
  it("offers every version except the one that is running, and requires a choice", async () => {
    serve();
    renderPage("developer");
    const user = userEvent.setup();
    const select = await screen.findByLabelText("Version to publish");
    await within(select).findByRole("option", { name: "Version 3" });
    expect(within(select).queryByRole("option", { name: "Version 2" })).not.toBeInTheDocument();
    expect(within(select).getByRole("option", { name: "Version 1" })).toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "Publish version" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Choose the version to publish.");
    expect(callsTo("POST", `${DEP}/releases`)).toHaveLength(0);
  });

  it("publishes the chosen version with the note, and the page shows the new version", async () => {
    serve();
    renderPage("developer");
    const user = userEvent.setup();
    const choose = await screen.findByLabelText("Version to publish");
    await within(choose).findByRole("option", { name: "Version 3" });
    await user.selectOptions(choose, "ver-3");
    await user.type(screen.getByLabelText("Release note (optional)"), " ship it ");
    await user.click(screen.getByRole("button", { name: "Publish version" }));

    expect(await screen.findByText(/runs version 3, released/)).toBeInTheDocument();
    expect(body(`${DEP}/releases`).body).toEqual({ version_id: "ver-3", note: "ship it" });
  });

  it("shows why publishing was refused", async () => {
    serve({}, HISTORY, {
      [`POST ${DEP}/releases`]: apiError(
        409,
        "version_already_current",
        "The deployment already runs that version.",
      ),
    });
    renderPage("developer");
    const user = userEvent.setup();
    const choose = await screen.findByLabelText("Version to publish");
    await within(choose).findByRole("option", { name: "Version 1" });
    await user.selectOptions(choose, "ver-1");
    await user.click(screen.getByRole("button", { name: "Publish version" }));
    expect(
      await screen.findByText("The deployment already runs that version."),
    ).toBeInTheDocument();
  });

  it("rolls back to the previous release, after asking", async () => {
    serve();
    renderPage("developer");
    const user = userEvent.setup();

    await user.click(
      await screen.findByRole("button", { name: "Roll back to the previous release" }),
    );
    expect(screen.getByText(/This adds a new release; nothing is deleted/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(callsTo("POST", `${DEP}/rollback`)).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Roll back to the previous release" }));
    await user.click(screen.getByRole("button", { name: "Confirm roll back" }));
    expect(await screen.findByText(/runs version 1, released/)).toBeInTheDocument();
    expect(body(`${DEP}/rollback`).body).toEqual({});
  });

  it("does not offer a rollback when there is only one release", async () => {
    serve({}, [release(1, { is_current: true })]);
    renderPage("developer");
    await screen.findByLabelText("Version to publish");
    await screen.findByText(/Release 1: version 1/);
    expect(
      screen.queryByRole("button", { name: "Roll back to the previous release" }),
    ).not.toBeInTheDocument();
  });
});

describe("running through the deployment", () => {
  it("starts a run of the pinned version and opens it", async () => {
    serve({}, HISTORY, { [`POST ${DEP}/runs`]: run({ id: "run-9", deployment_id: "dep-1" }) });
    renderPage("developer");
    const user = userEvent.setup();

    expect(await screen.findByText(/It runs version 2, whatever the agent/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Run" }));
    expect(screen.getByText("Write a message for the agent.")).toBeInTheDocument();

    await user.type(screen.getByLabelText("Message"), "What is 2+2?");
    await user.click(screen.getByRole("button", { name: "Run" }));

    await vi.waitFor(() => expect(router.push).toHaveBeenCalledWith("/orgs/org-1/runs/run-9"));
    const sent = body(`${DEP}/runs`);
    expect(sent.body).toEqual({ message: "What is 2+2?" });
    expect(sent.headers?.["Idempotency-Key"]).toBeTruthy();
  });

  it("shows why a run could not start", async () => {
    serve({}, HISTORY, {
      [`POST ${DEP}/runs`]: apiError(
        409,
        "org_runs_stopped",
        "Runs are stopped for this organization.",
      ),
    });
    renderPage("owner");
    const user = userEvent.setup();
    await user.type(await screen.findByLabelText("Message"), "Hello");
    await user.click(screen.getByRole("button", { name: "Run" }));
    expect(await screen.findByText("Runs are stopped for this organization.")).toBeInTheDocument();
    expect(router.push).not.toHaveBeenCalled();
  });
});
