import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { DeploymentsListPage } from "@/features/deployments/deployments-list-page";
import type { OrgRole } from "@/lib/api/types";
import { agent, inOrg, listItem, pageOf } from "@/test/agents";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { deployment } from "@/test/deployments";
import { nav, resetNavigation, router } from "@/test/next-navigation";
import { renderWithQuery } from "@/test/render";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const LIST = "GET /organizations/org-1/deployments";
const AGENTS = "GET /organizations/org-1/agents";
const CREATE = "POST /organizations/org-1/deployments";

const renderPage = (role: OrgRole) => renderWithQuery(inOrg(role, <DeploymentsListPage />));

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
  nav.params = { orgId: "org-1" };
});

describe("DeploymentsListPage", () => {
  it("lists deployments with their agent, version and status, each linking to its page", async () => {
    routeApi({
      [LIST]: pageOf([
        deployment(),
        deployment({ id: "dep-2", name: "Staging", slug: "staging", status: "paused", version: 1 }),
      ]),
    });
    renderPage("member");

    const first = await screen.findByRole("link", { name: /Math helper \(production\)/ });
    expect(first).toHaveAttribute("href", "/orgs/org-1/deployments/dep-1");
    expect(within(first).getByText("Active")).toBeInTheDocument();
    expect(within(first).getByText(/math-helper/)).toBeInTheDocument();
    expect(within(first).getByText(/version 2/)).toBeInTheDocument();
    const second = screen.getByRole("link", { name: /Staging/ });
    expect(within(second).getByText("Paused")).toBeInTheDocument();
    expect(screen.getByText("2 deployments")).toBeInTheDocument();
  });

  it("explains an empty list differently to people who can and cannot publish", async () => {
    routeApi({ [LIST]: pageOf([]) });
    const { unmount } = renderPage("developer");
    expect(await screen.findByText("Nothing is deployed yet")).toBeInTheDocument();
    expect(screen.getByText(/Publish an agent to give it a stable name/)).toBeInTheDocument();
    unmount();

    renderPage("member");
    expect(
      await screen.findByText(/Owners, admins and developers can publish agents/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Publish an agent" })).not.toBeInTheDocument();
  });

  it("filters by status", async () => {
    routeApi({ [LIST]: pageOf([deployment()]) });
    renderPage("owner");
    const user = userEvent.setup();
    await screen.findByText("Math helper (production)");

    await user.selectOptions(screen.getByLabelText("Status"), "paused");

    await vi.waitFor(() =>
      expect(
        callsTo("GET", "/organizations/org-1/deployments").some(
          ([, options]) => (options as { query?: { status?: string } }).query?.status === "paused",
        ),
      ).toBe(true),
    );
  });

  it("asks for more when there are more than one page", async () => {
    routeApi({ [LIST]: pageOf([deployment()], 45) });
    renderPage("owner");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Show more" }));
    await vi.waitFor(() =>
      expect(
        callsTo("GET", "/organizations/org-1/deployments").some(
          ([, options]) => (options as { query?: { limit?: number } }).query?.limit === 40,
        ),
      ).toBe(true),
    );
  });
});

describe("publishing an agent", () => {
  const disabled = agent({ id: "agent-9", name: "Switched off", status: "disabled" });
  const noVersion = agent({ id: "agent-8", name: "Empty", current_version: null });

  function open(overrides: Record<string, unknown> = {}) {
    routeApi({
      [LIST]: pageOf([]),
      [AGENTS]: pageOf([agent(), disabled, noVersion].map(listItem)),
      ...overrides,
    });
    renderPage("developer");
  }

  it("offers only agents that can run and have a version", async () => {
    open();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Publish an agent" }));
    const select = await screen.findByLabelText("Agent");
    await within(select).findByRole("option", { name: /Math helper/ });
    expect(within(select).queryByRole("option", { name: /Switched off/ })).not.toBeInTheDocument();
    expect(within(select).queryByRole("option", { name: /Empty/ })).not.toBeInTheDocument();
  });

  it("checks the form before sending anything", async () => {
    open();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Publish an agent" }));
    await screen.findByRole("option", { name: /Math helper/ });

    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Choose the agent to publish.");
    await user.selectOptions(screen.getByLabelText("Agent"), "agent-1");
    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(screen.getByRole("alert")).toHaveTextContent("Give the deployment a name.");
    await user.type(screen.getByLabelText("Name"), "Prod");
    await user.type(screen.getByLabelText("Slug (optional)"), "Not Valid");
    await user.click(screen.getByRole("button", { name: "Publish" }));
    expect(screen.getByRole("alert")).toHaveTextContent("lowercase letters, digits and hyphens");
    expect(callsTo("POST", "/organizations/org-1/deployments")).toHaveLength(0);
  });

  it("publishes and opens the new deployment", async () => {
    open({ [CREATE]: deployment({ id: "dep-new" }) });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Publish an agent" }));
    await screen.findByRole("option", { name: /Math helper/ });
    await user.selectOptions(screen.getByLabelText("Agent"), "agent-1");
    await user.type(screen.getByLabelText("Name"), "  Prod  ");
    await user.type(screen.getByLabelText("Slug (optional)"), "prod");
    await user.type(screen.getByLabelText("Release note (optional)"), "first");
    await user.click(screen.getByRole("button", { name: "Publish" }));

    await vi.waitFor(() =>
      expect(router.push).toHaveBeenCalledWith("/orgs/org-1/deployments/dep-new"),
    );
    const [[, options]] = callsTo("POST", "/organizations/org-1/deployments");
    expect((options as { body: unknown }).body).toEqual({
      agent_id: "agent-1",
      name: "Prod",
      slug: "prod",
      note: "first",
    });
  });

  it("shows why publishing failed", async () => {
    open({
      [CREATE]: apiError(409, "deployment_slug_taken", "That slug is already used."),
    });
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Publish an agent" }));
    await screen.findByRole("option", { name: /Math helper/ });
    await user.selectOptions(screen.getByLabelText("Agent"), "agent-1");
    await user.type(screen.getByLabelText("Name"), "Prod");
    await user.click(screen.getByRole("button", { name: "Publish" }));

    expect(await screen.findByText("That slug is already used.")).toBeInTheDocument();
    expect(router.push).not.toHaveBeenCalled();
  });
});
