import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { WebhooksListPage } from "@/features/webhooks/webhooks-list-page";
import type { OrgRole } from "@/lib/api/types";
import { inOrg, pageOf } from "@/test/agents";
import { apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { deployment } from "@/test/deployments";
import { nav, resetNavigation, router } from "@/test/next-navigation";
import { renderWithQuery } from "@/test/render";
import { WEBHOOK_SECRET, webhook, withSecret } from "@/test/webhooks";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const LIST = "GET /organizations/org-1/webhooks";
const CREATE = "POST /organizations/org-1/webhooks";
const DEPLOYMENTS = "GET /organizations/org-1/deployments";

const renderPage = (role: OrgRole) => renderWithQuery(inOrg(role, <WebhooksListPage />));

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
  nav.params = { orgId: "org-1" };
});

describe("the list", () => {
  it("shows each webhook with what it runs, its counts and whether it is on", async () => {
    routeApi({
      [LIST]: pageOf([
        webhook(),
        webhook({ id: "wh-2", name: "Tickets", enabled: false, last_delivery_at: null }),
      ]),
    });
    renderPage("member");

    const first = (await screen.findByRole("link", { name: /New orders/ })).closest("li")!;
    expect(first.querySelector("a")).toHaveAttribute("href", "/orgs/org-1/webhooks/wh-1");
    expect(within(first).getByText(/Runs Math helper \(production\)/)).toBeInTheDocument();
    expect(within(first).getByText(/3 accepted · 1 rejected/)).toBeInTheDocument();
    expect(within(first).getByText("On")).toBeInTheDocument();

    const second = screen.getByRole("link", { name: /Tickets/ }).closest("li")!;
    expect(within(second).getByText("Nothing delivered yet")).toBeInTheDocument();
    expect(within(second).getByText("Off")).toBeInTheDocument();
    // A list never carries a secret, so there is none to show.
    expect(screen.queryByTestId("webhook-secret")).not.toBeInTheDocument();
  });

  it("explains an empty list differently to people who can and cannot create webhooks", async () => {
    routeApi({ [LIST]: pageOf([]) });
    const { unmount } = renderPage("developer");
    expect(await screen.findByText("No webhooks yet")).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "New webhook" })).toBeInTheDocument();
    unmount();

    renderPage("member");
    expect(
      await screen.findByText(/Owners, admins and developers can create webhooks/),
    ).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "New webhook" })).not.toBeInTheDocument();
  });
});

describe("creating a webhook", () => {
  function open(created = withSecret({ id: "wh-new" })) {
    routeApi({
      [LIST]: pageOf([]),
      [DEPLOYMENTS]: pageOf([
        deployment(),
        deployment({ id: "dep-9", name: "Retired one", slug: "old", status: "retired" }),
      ]),
      [CREATE]: created,
    });
    renderPage("developer");
  }

  async function openForm() {
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "New webhook" }));
    await screen.findByRole("option", { name: /Math helper \(production\)/ });
    return user;
  }

  it("offers only deployments that can still run", async () => {
    open();
    await openForm();
    const select = screen.getByLabelText("Deployment");
    expect(within(select).queryByRole("option", { name: /Retired one/ })).not.toBeInTheDocument();
  });

  it("checks the form before sending anything", async () => {
    open();
    const user = await openForm();
    const submit = () => user.click(screen.getByRole("button", { name: "Create webhook" }));
    const alert = () => screen.getByRole("alert");

    await submit();
    expect(alert()).toHaveTextContent("Choose the deployment to run.");
    await user.selectOptions(screen.getByLabelText("Deployment"), "dep-1");
    await submit();
    expect(alert()).toHaveTextContent("Give the webhook a name.");
    await user.type(screen.getByLabelText("Name"), "Orders");
    await submit();
    expect(alert()).toHaveTextContent("Write what the agent should do");
    await user.type(
      screen.getByLabelText("What the agent should do with each delivery"),
      "Summarise.",
    );
    await user.type(screen.getByLabelText("Deliveries per minute (optional)"), "0");
    await submit();
    expect(alert()).toHaveTextContent("at least 1");
    expect(callsTo("POST", "/organizations/org-1/webhooks")).toHaveLength(0);
  });

  it("shows the secret once, then opens the webhook without keeping it", async () => {
    open();
    const user = await openForm();
    await user.selectOptions(screen.getByLabelText("Deployment"), "dep-1");
    await user.type(screen.getByLabelText("Name"), "  Orders  ");
    await user.type(
      screen.getByLabelText("What the agent should do with each delivery"),
      "Summarise.",
    );
    await user.type(screen.getByLabelText("Deliveries per minute (optional)"), "30");
    await user.click(screen.getByRole("button", { name: "Create webhook" }));

    expect(await screen.findByTestId("webhook-secret")).toHaveTextContent(WEBHOOK_SECRET);
    expect(screen.getByText(/It will not be shown again/)).toBeInTheDocument();
    const [, options] = callsTo("POST", "/organizations/org-1/webhooks")[0];
    expect((options as { body: unknown }).body).toEqual({
      deployment_id: "dep-1",
      name: "Orders",
      instruction: "Summarise.",
      enabled: true,
      rate_limit_per_minute: 30,
    });
    expect(router.push).not.toHaveBeenCalled();

    await user.click(screen.getByRole("button", { name: "I have saved it" }));
    expect(router.push).toHaveBeenCalledWith("/orgs/org-1/webhooks/wh-new");
    expect(screen.queryByTestId("webhook-secret")).not.toBeInTheDocument();
  });
});
