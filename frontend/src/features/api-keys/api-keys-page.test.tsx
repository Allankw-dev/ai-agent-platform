import { screen, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { ApiKeysPage } from "@/features/api-keys/api-keys-page";
import type { ApiKey, OrgRole } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { inOrg, pageOf } from "@/test/agents";
import { apiKey, createdKey, SECRET } from "@/test/api-keys";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
import { deployment } from "@/test/deployments";
import { nav, resetNavigation } from "@/test/next-navigation";
import { renderWithQuery } from "@/test/render";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const KEYS = "/organizations/org-1/api-keys";
// Close to midnight UTC on purpose: the day shown depends on the viewer's time zone.
const LAST_USED = "2026-11-25T23:30:00Z";
const EXPIRES = "2027-01-31T23:59:59Z";
const DEPLOYMENTS = "GET /organizations/org-1/deployments";

/** Plays the server: changes show up when the list is fetched again. */
function serve(initial: ApiKey[], extra: Record<string, unknown> = {}) {
  let keys = initial;
  routeApi({
    [`GET ${KEYS}`]: () => pageOf(keys),
    [DEPLOYMENTS]: pageOf([
      deployment(),
      deployment({ id: "dep-2", name: "Staging", slug: "staging" }),
      deployment({ id: "dep-3", name: "Old", slug: "old", status: "retired" }),
    ]),
    [`POST ${KEYS}`]: () => {
      const created = createdKey({ id: "key-new", name: "New key" });
      keys = [created, ...keys];
      return created;
    },
    [`POST ${KEYS}/key-1/rotate`]: () =>
      createdKey({ id: "key-rotated", rotated_from_id: "key-1" }),
    [`POST ${KEYS}/key-1/revoke`]: () => {
      keys = keys.map((k) => (k.id === "key-1" ? { ...k, status: "revoked" as const } : k));
      return keys[0];
    },
    ...extra,
  });
}

const renderPage = (role: OrgRole) => renderWithQuery(inOrg(role, <ApiKeysPage />));
const sent = () => (callsTo("POST", KEYS)[0][1] as { body: unknown }).body;

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
  nav.params = { orgId: "org-1" };
});

describe("who sees it", () => {
  it.each(["developer", "member"] as const)("tells a %s it is for owners and admins", (role) => {
    serve([apiKey()]);
    renderPage(role);
    expect(screen.getByText("Only owners and admins can manage API keys.")).toBeInTheDocument();
    expect(callsTo("GET", KEYS)).toHaveLength(0);
  });
});

describe("the list", () => {
  it("shows each key without its secret, with what it can do and when it was used", async () => {
    serve([
      apiKey({
        last_used_at: LAST_USED,
        expires_at: EXPIRES,
        rate_limit_per_minute: 30,
        deployment_ids: ["dep-1", "dep-2"],
        scopes: ["runs:create"],
      }),
      apiKey({ id: "key-2", name: "Old script", status: "revoked", prefix: "apk_ffff0000" }),
    ]);
    renderPage("admin");

    const first = (await screen.findByText("Billing service")).closest("li")!;
    expect(within(first).getByText("Active")).toBeInTheDocument();
    expect(within(first).getByText(/apk_ab12cd34…/)).toBeInTheDocument();
    expect(within(first).getByText(/runs:create/)).toBeInTheDocument();
    expect(within(first).getByText(/2 deployments/)).toBeInTheDocument();
    // Dates are shown in the viewer's time zone, so expect what the app itself would print.
    expect(
      within(first).getByText((text) => text.includes(`Last used ${formatDateTime(LAST_USED)}`)),
    ).toBeInTheDocument();
    expect(
      within(first).getByText((text) => text.includes(`Expires ${formatDateTime(EXPIRES)}`)),
    ).toBeInTheDocument();
    expect(within(first).getByText(/30 requests\/min/)).toBeInTheDocument();
    expect(within(first).getByRole("button", { name: "Rotate" })).toBeInTheDocument();

    const second = screen.getByText("Old script").closest("li")!;
    expect(within(second).getByText("Revoked")).toBeInTheDocument();
    expect(within(second).getByText(/Never used/)).toBeInTheDocument();
    expect(within(second).getByText(/Every deployment/)).toBeInTheDocument();
    expect(within(second).queryByRole("button", { name: "Rotate" })).not.toBeInTheDocument();
    expect(within(second).queryByRole("button", { name: "Revoke" })).not.toBeInTheDocument();
    // Only the short prefix is ever listed, never a key.
    expect(screen.queryByTestId("api-key-secret")).not.toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(SECRET);
  });

  it("explains an empty list", async () => {
    serve([]);
    renderPage("owner");
    expect(await screen.findByText("No API keys yet")).toBeInTheDocument();
  });

  it("shows how to call a deployment", async () => {
    serve([]);
    renderPage("owner");
    expect(await screen.findByText(/Authorization: Bearer \$API_KEY/)).toBeInTheDocument();
  });
});

describe("creating a key", () => {
  async function openForm() {
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Create key" }));
    return user;
  }

  it("checks the form before sending anything", async () => {
    serve([]);
    renderPage("owner");
    const user = await openForm();
    const submit = () => user.click(screen.getByRole("button", { name: "Create key" }));
    const alert = () => screen.getByRole("alert");

    await submit();
    expect(alert()).toHaveTextContent("Give the key a name.");
    await user.type(screen.getByLabelText("Name"), "CI");
    await user.click(screen.getByLabelText(/Start runs/));
    await user.click(screen.getByLabelText(/Read runs and their events/));
    await submit();
    expect(alert()).toHaveTextContent("Choose at least one thing the key may do.");
    await user.click(screen.getByLabelText(/Start runs/));
    await user.click(screen.getByLabelText("Only these deployments"));
    await submit();
    expect(alert()).toHaveTextContent("Choose the deployments this key may call");
    await user.click(screen.getByLabelText("Every deployment, including ones published later"));
    await user.type(screen.getByLabelText("Expires (optional)"), "2020-01-01");
    await submit();
    expect(alert()).toHaveTextContent("The expiry date must be in the future.");
    await user.clear(screen.getByLabelText("Expires (optional)"));
    await user.type(screen.getByLabelText("Requests per minute (optional)"), "0");
    await submit();
    expect(alert()).toHaveTextContent("whole number, at least 1");

    expect(callsTo("POST", KEYS)).toHaveLength(0);
  });

  it("offers only deployments that can still be called", async () => {
    serve([]);
    renderPage("owner");
    const user = await openForm();
    await user.click(screen.getByLabelText("Only these deployments"));
    expect(await screen.findByLabelText(/Math helper \(production\)/)).toBeInTheDocument();
    expect(screen.getByLabelText(/Staging/)).toBeInTheDocument();
    expect(screen.queryByLabelText(/Old/)).not.toBeInTheDocument(); // retired
  });

  it("creates a key for every deployment and shows the secret once", async () => {
    serve([apiKey()]);
    renderPage("admin");
    const user = await openForm();
    await user.type(screen.getByLabelText("Name"), "  New key ");
    await user.click(screen.getByRole("button", { name: "Create key" }));

    expect(await screen.findByTestId("api-key-secret")).toHaveTextContent(SECRET);
    expect(screen.getByRole("heading", { name: /Your new key “New key”/ })).toBeInTheDocument();
    expect(sent()).toEqual({ name: "New key", scopes: ["runs:create", "runs:read"] });
    // The list refreshed, and no secret is in it.
    expect(await screen.findAllByText(/apk_ab12cd34…/)).toHaveLength(2);
    // While the key is on screen there is no way to start another creation by accident.
    expect(screen.queryByRole("button", { name: "Create key" })).not.toBeInTheDocument();

    await user.click(screen.getByRole("button", { name: "I have saved it" }));
    expect(screen.queryByTestId("api-key-secret")).not.toBeInTheDocument();
    expect(document.body).not.toHaveTextContent(SECRET);
    expect(screen.getByRole("button", { name: "Create key" })).toBeInTheDocument();
  });

  it("sends the chosen deployments, expiry and limit", async () => {
    serve([]);
    renderPage("owner");
    const user = await openForm();
    await user.type(screen.getByLabelText("Name"), "Reader");
    await user.click(screen.getByLabelText(/Start runs/)); // untick: read only
    await user.click(screen.getByLabelText("Only these deployments"));
    await user.click(await screen.findByLabelText(/Staging/));
    await user.type(screen.getByLabelText("Expires (optional)"), "2099-12-31");
    await user.type(screen.getByLabelText("Requests per minute (optional)"), "25");
    await user.click(screen.getByRole("button", { name: "Create key" }));

    await screen.findByTestId("api-key-secret");
    const body = sent() as Record<string, unknown>;
    expect(body).toMatchObject({
      name: "Reader",
      scopes: ["runs:read"],
      deployment_ids: ["dep-2"],
      rate_limit_per_minute: 25,
    });
    // "End of that day" is the viewer's local 23:59:59, whatever the time zone.
    expect(body.expires_at).toBe(new Date("2099-12-31T23:59:59").toISOString());
  });

  it("shows why creating failed and keeps the form", async () => {
    serve([], {
      [`POST ${KEYS}`]: apiError(409, "api_key_limit_reached", "Too many active keys."),
    });
    renderPage("owner");
    const user = await openForm();
    await user.type(screen.getByLabelText("Name"), "One more");
    await user.click(screen.getByRole("button", { name: "Create key" }));
    expect(await screen.findByText("Too many active keys.")).toBeInTheDocument();
    expect(screen.queryByTestId("api-key-secret")).not.toBeInTheDocument();
  });
});

describe("rotating and revoking", () => {
  it("rotates after asking, and shows the replacement once", async () => {
    serve([apiKey()]);
    renderPage("owner");
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Rotate" }));
    expect(screen.getByText(/The old key keeps working until you revoke it/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(callsTo("POST", `${KEYS}/key-1/rotate`)).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Rotate" }));
    await user.click(screen.getByRole("button", { name: "Yes, rotate" }));
    expect(await screen.findByTestId("api-key-secret")).toHaveTextContent(SECRET);
    expect(
      screen.getByRole("heading", { name: /Replacement for “Billing service”/ }),
    ).toBeInTheDocument();
    expect(callsTo("POST", `${KEYS}/key-1/rotate`)).toHaveLength(1);
  });

  it("revokes after asking, and the list shows it revoked", async () => {
    serve([apiKey()]);
    renderPage("admin");
    const user = userEvent.setup();

    await user.click(await screen.findByRole("button", { name: "Revoke" }));
    expect(
      screen.getByText(/stop working immediately, and this cannot be undone/),
    ).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Cancel" }));
    expect(callsTo("POST", `${KEYS}/key-1/revoke`)).toHaveLength(0);

    await user.click(screen.getByRole("button", { name: "Revoke" }));
    await user.click(screen.getByRole("button", { name: "Yes, revoke" }));
    expect(await screen.findByText("Revoked")).toBeInTheDocument();
    expect(screen.queryByRole("button", { name: "Revoke" })).not.toBeInTheDocument();
    expect(callsTo("POST", `${KEYS}/key-1/revoke`)).toHaveLength(1);
  });

  it("shows why a change was refused", async () => {
    serve([apiKey()], {
      [`POST ${KEYS}/key-1/revoke`]: apiError(404, "api_key_not_found", "API key not found."),
    });
    renderPage("owner");
    const user = userEvent.setup();
    await user.click(await screen.findByRole("button", { name: "Revoke" }));
    await user.click(screen.getByRole("button", { name: "Yes, revoke" }));
    expect(await screen.findByText("API key not found.")).toBeInTheDocument();
  });
});
