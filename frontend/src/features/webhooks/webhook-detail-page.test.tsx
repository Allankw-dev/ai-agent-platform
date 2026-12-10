import { screen } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { WebhookDetailPage } from "@/features/webhooks/webhook-detail-page";
import type { OrgRole, Webhook, WebhookDelivery } from "@/lib/api/types";
import { inOrg, pageOf } from "@/test/agents";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { nav, resetNavigation, router } from "@/test/next-navigation";
import { renderWithQuery } from "@/test/render";
import { WEBHOOK_SECRET, delivery, webhook } from "@/test/webhooks";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const WH = "/organizations/org-1/webhooks/wh-1";

/** Plays the server for one webhook: changes made through the page show up when it is re-read. */
function serve(start: Partial<Webhook> = {}, deliveries: WebhookDelivery[] = []) {
  let current = webhook(start);
  routeApi({
    [`GET ${WH}`]: () => current,
    [`GET ${WH}/deliveries`]: () => pageOf(deliveries),
    [`POST ${WH}/disable`]: () => (current = { ...current, enabled: false }),
    [`POST ${WH}/enable`]: () => (current = { ...current, enabled: true }),
    [`POST ${WH}/rotate-secret`]: () => {
      current = { ...current, secret_rotated_at: "2026-12-10T08:00:00Z" };
      return { ...current, secret: WEBHOOK_SECRET };
    },
    [`PATCH ${WH}`]: ({ body }: { body: Partial<Webhook> }) => (current = { ...current, ...body }),
    [`DELETE ${WH}`]: undefined,
  });
}

const renderPage = (role: OrgRole) => renderWithQuery(inOrg(role, <WebhookDetailPage />));

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
  nav.params = { orgId: "org-1", webhookId: "wh-1" };
});

describe("the webhook", () => {
  it("shows its address, how to sign, its counts and what it asks the agent", async () => {
    serve({}, [delivery("1"), delivery("2", { run_status: "failed" })]);
    renderPage("member");

    expect(await screen.findByRole("heading", { name: "New orders" })).toBeInTheDocument();
    expect(screen.getByTestId("webhook-url")).toHaveTextContent(/\/api\/v1\/hooks\/wh-1$/);
    expect(screen.getAllByText(/HMAC-SHA256/).length).toBeGreaterThan(0);
    expect(screen.getByText("Summarise the new order.")).toBeInTheDocument();
    expect(screen.getByText(/3 \(each started a run\)/)).toBeInTheDocument();
    expect(await screen.findByText("evt_1")).toBeInTheDocument();
    expect(screen.getByText("Failed")).toBeInTheDocument();
    expect(screen.getAllByRole("link", { name: "View run" })[0]).toHaveAttribute(
      "href",
      "/orgs/org-1/runs/run-1",
    );
    // Members can look but not change anything, and there is never a secret on this page.
    expect(screen.queryByRole("button", { name: "Rotate secret" })).not.toBeInTheDocument();
    expect(screen.queryByTestId("webhook-secret")).not.toBeInTheDocument();
  });

  it("says when it does not exist", async () => {
    routeApi({ [`GET ${WH}`]: apiError(404, "webhook_not_found", "Webhook not found.") });
    renderPage("owner");
    expect(await screen.findByText("Webhook not found")).toBeInTheDocument();
  });
});

describe("managing it", () => {
  it("switches it off and on", async () => {
    serve();
    renderPage("developer");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Switch off" }));
    expect(await screen.findByRole("button", { name: "Switch on" })).toBeInTheDocument();
    expect(screen.getByText("Off")).toBeInTheDocument();
  });

  it("asks before rotating, then shows the new secret once", async () => {
    serve();
    renderPage("developer");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Rotate secret" }));
    expect(screen.getByText(/stops working at once/)).toBeInTheDocument();
    expect(callsTo("POST", `${WH}/rotate-secret`)).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Yes, rotate it" }));
    expect(await screen.findByTestId("webhook-secret")).toHaveTextContent(WEBHOOK_SECRET);
    await user.click(screen.getByRole("button", { name: "I have saved it" }));
    expect(screen.queryByTestId("webhook-secret")).not.toBeInTheDocument();
  });

  it("sends only what changed, and null to go back to the default rate", async () => {
    serve({ rate_limit_per_minute: 30 });
    renderPage("developer");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Edit" }));
    await user.clear(screen.getByLabelText("Deliveries per minute (optional)"));
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    await vi.waitFor(() => expect(callsTo("PATCH", WH)).toHaveLength(1));
    expect((callsTo("PATCH", WH)[0][1] as { body: unknown }).body).toEqual({
      rate_limit_per_minute: null,
    });
  });

  it("asks before deleting, then goes back to the list", async () => {
    serve();
    renderPage("owner");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Delete" }));
    expect(screen.getByText(/Runs it already started are kept/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Yes, delete it" }));
    await vi.waitFor(() => expect(router.push).toHaveBeenCalledWith("/orgs/org-1/webhooks"));
  });
});
