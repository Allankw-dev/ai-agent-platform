import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { IntegrationsPage } from "@/features/integrations/integrations-page";
import { OrgProvider } from "@/features/orgs/org-context";
import type { Integration, OrgRole } from "@/lib/api/types";
import { aiConnection } from "@/test/agents";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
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

const SECRET = "xoxb-1234567890-SUPER-SECRET";
const LIST = "GET /organizations/org-1/integrations";
const BASE = "/organizations/org-1/integrations";

function integration(overrides: Partial<Integration> = {}): Integration {
  return {
    id: "int-1",
    provider: "slack",
    name: "Team Slack",
    status: "active",
    config: { allowed_channels: ["C0123456789"] },
    has_credential: false,
    credential_set_by_id: null,
    credential_set_by_name: null,
    credential_updated_at: null,
    created_at: "2026-11-16T09:00:00Z",
    updated_at: "2026-11-16T09:00:00Z",
    ...overrides,
  };
}

const withSecret = (): Integration =>
  integration({
    has_credential: true,
    credential_set_by_id: "u-1",
    credential_set_by_name: "Ada Admin",
    credential_updated_at: "2026-11-16T10:00:00Z",
  });

const page = (items: Integration[]) => ({ items, total: items.length, limit: 50, offset: 0 });

function renderAs(role: OrgRole) {
  const org = { id: "org-1", name: "Acme", slug: "acme", created_at: "x", role };
  return renderWithQuery(
    <OrgProvider value={org}>
      <IntegrationsPage />
    </OrgProvider>,
  );
}

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
});

describe("who sees what", () => {
  it("shows members a notice and never calls the API", () => {
    renderAs("member");
    expect(
      screen.getByText(/Only owners, admins and developers can see integrations/),
    ).toBeInTheDocument();
    expect(apiFetch).not.toHaveBeenCalled();
  });

  it("lets developers see integrations but not change anything", async () => {
    routeApi({ [LIST]: page([withSecret()]) });
    renderAs("developer");
    expect(await screen.findByText("Team Slack")).toBeInTheDocument();
    expect(screen.getByText(/Only owners and admins can add or change/)).toBeInTheDocument();
    expect(screen.queryByRole("button")).not.toBeInTheDocument();
    expect(screen.getByText(/Secret saved by Ada Admin/)).toBeInTheDocument();
  });

  it.each(["owner", "admin"] as const)("lets %ss manage integrations", async (role) => {
    routeApi({ [LIST]: page([withSecret()]) });
    renderAs(role);
    await screen.findByText("Team Slack");
    expect(screen.getByRole("button", { name: "Add integration" })).toBeInTheDocument();
    expect(
      screen.getByRole("button", { name: "Replace secret for Team Slack" }),
    ).toBeInTheDocument();
    expect(screen.getByRole("button", { name: "Delete Team Slack" })).toBeInTheDocument();
  });
});

describe("the list", () => {
  it("says whether a secret is saved, by whom and when, and never shows it", async () => {
    routeApi({
      [LIST]: page([
        withSecret(),
        integration({
          id: "int-2",
          provider: "http",
          name: "Weather API",
          config: { allowed_hosts: [] },
        }),
      ]),
    });
    renderAs("admin");
    await screen.findByText("Team Slack");
    expect(screen.getByText(/Secret saved by Ada Admin on/)).toBeInTheDocument();
    expect(screen.getByText("No secret saved.")).toBeInTheDocument();
    expect(screen.getByText(/Allowed channels: C0123456789/)).toBeInTheDocument();
    expect(screen.getByText(/No hosts allowed yet/)).toBeInTheDocument();
  });

  it("explains an empty list differently to managers and developers", async () => {
    routeApi({ [LIST]: page([]) });
    const { unmount } = renderAs("admin");
    expect(await screen.findByText(/No integrations yet. Add one/)).toBeInTheDocument();
    expect(screen.getByText(/No AI provider is connected yet. Connect one/)).toBeInTheDocument();
    unmount();
    renderAs("developer");
    expect(await screen.findAllByText(/An owner or admin can add one/)).toHaveLength(2);
  });

  it("shows a load error", async () => {
    routeApi({ [LIST]: apiError(500, "boom", "The server had a problem.") });
    renderAs("admin");
    expect(await screen.findByText("The server had a problem.")).toBeInTheDocument();
  });
});

describe("adding an integration", () => {
  it("sends the settings and the secret together, so neither is saved without the other", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([]),
      [`POST ${BASE}`]: withSecret(),
    });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Add integration" }));

    await user.selectOptions(screen.getByLabelText("Type"), "slack");
    await user.type(screen.getByLabelText("Name"), "Team Slack");
    await user.type(screen.getByLabelText("Allowed channels"), "C0123456789");
    const secretBox = screen.getByLabelText("Secret (optional)");
    expect(secretBox).toHaveAttribute("type", "password");
    await user.type(secretBox, SECRET);
    await user.click(screen.getByRole("button", { name: "Add integration", hidden: false }));

    await waitFor(() => expect(callsTo("POST", BASE)).toHaveLength(1));
    const [, createOptions] = callsTo("POST", BASE)[0] as [string, { body: unknown }];
    expect(createOptions.body).toEqual({
      provider: "slack",
      name: "Team Slack",
      config: { allowed_channels: ["C0123456789"] },
      secret: SECRET,
    });
    await waitFor(() =>
      expect(screen.queryByLabelText("Secret (optional)")).not.toBeInTheDocument(),
    );
    expect(document.body.textContent).not.toContain(SECRET);
  });

  it("sends no secret when none was typed", async () => {
    const user = userEvent.setup();
    routeApi({ [LIST]: page([]), [`POST ${BASE}`]: integration() });
    renderAs("owner");
    await user.click(await screen.findByRole("button", { name: "Add integration" }));
    await user.type(screen.getByLabelText("Name"), "Weather API");
    await user.type(screen.getByLabelText("Allowed hosts"), "api.example.com");
    await user.click(screen.getByRole("button", { name: "Add integration" }));
    await waitFor(() => expect(callsTo("POST", BASE)).toHaveLength(1));
    const [, options] = callsTo("POST", BASE)[0] as [string, { body: { config: unknown } }];
    expect(options.body.config).toEqual({
      allowed_hosts: ["api.example.com"],
      auth_header: "Authorization",
      auth_scheme: "Bearer",
    });
    expect(options.body).not.toHaveProperty("secret");
  });

  it("asks for a name before calling the API", async () => {
    const user = userEvent.setup();
    routeApi({ [LIST]: page([]) });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Add integration" }));
    await user.click(screen.getByRole("button", { name: "Add integration" }));
    expect(await screen.findByText(/at least 2 characters/)).toBeInTheDocument();
    expect(callsTo("POST", BASE)).toHaveLength(0);
  });

  it("shows the server's reason when the settings are refused", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([]),
      [`POST ${BASE}`]: apiError(
        422,
        "invalid_integration_config",
        "allowed_hosts: 'http://x.com' is not a valid host name.",
      ),
    });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Add integration" }));
    await user.type(screen.getByLabelText("Name"), "Weather API");
    await user.type(screen.getByLabelText("Allowed hosts"), "http://x.com");
    await user.click(screen.getByRole("button", { name: "Add integration" }));
    expect(await screen.findByText(/is not a valid host name/)).toBeInTheDocument();
    expect(screen.getByLabelText("Name")).toBeInTheDocument(); // the form stays open
  });

  it("keeps the form open when the secret could not be saved, so trying again works", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([]),
      [`POST ${BASE}`]: apiError(
        503,
        "credentials_not_configured",
        "Saving and using credentials needs CREDENTIAL_ENCRYPTION_KEY to be set on the server.",
      ),
    });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Add integration" }));
    await user.type(screen.getByLabelText("Name"), "Team Slack");
    await user.type(screen.getByLabelText("Secret (optional)"), SECRET);
    await user.click(screen.getByRole("button", { name: "Add integration" }));
    expect(await screen.findByText(/CREDENTIAL_ENCRYPTION_KEY/)).toBeInTheDocument();
    expect(screen.getByLabelText("Name")).toHaveValue("Team Slack");
    expect(document.body.textContent).not.toContain(SECRET);
  });
});

describe("secrets", () => {
  it("saves a replacement secret, then clears the box", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([withSecret()]),
      [`PUT ${BASE}/int-1/credential`]: withSecret(),
    });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Replace secret for Team Slack" }));
    const box = screen.getByLabelText("New secret");
    expect(box).toHaveAttribute("type", "password");
    expect(box).toHaveValue("");
    await user.type(box, SECRET);
    await user.click(screen.getByRole("button", { name: "Save secret" }));

    await waitFor(() => expect(callsTo("PUT", `${BASE}/int-1/credential`)).toHaveLength(1));
    const [, options] = callsTo("PUT", `${BASE}/int-1/credential`)[0] as [
      string,
      { body: unknown },
    ];
    expect(options.body).toEqual({ secret: SECRET });
    await waitFor(() => expect(screen.queryByLabelText("New secret")).not.toBeInTheDocument());
    expect(document.body.textContent).not.toContain(SECRET);
  });

  it("never leaves a rejected secret on screen", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([integration()]),
      [`PUT ${BASE}/int-1/credential`]: apiError(
        503,
        "credentials_not_configured",
        "Saving and using credentials needs CREDENTIAL_ENCRYPTION_KEY to be set on the server.",
      ),
    });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Add secret for Team Slack" }));
    await user.type(screen.getByLabelText("Secret"), SECRET);
    await user.click(screen.getByRole("button", { name: "Save secret" }));
    expect(await screen.findByText(/CREDENTIAL_ENCRYPTION_KEY/)).toBeInTheDocument();
    expect(screen.getByLabelText("Secret")).toHaveValue("");
    expect(screen.getByRole("button", { name: "Save secret" })).toBeDisabled();
  });

  it("will not send an empty secret", async () => {
    const user = userEvent.setup();
    routeApi({ [LIST]: page([integration()]) });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Add secret for Team Slack" }));
    expect(screen.getByRole("button", { name: "Save secret" })).toBeDisabled();
  });

  it("removes a secret only after confirmation", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([withSecret()]),
      [`DELETE ${BASE}/int-1/credential`]: undefined,
    });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Replace secret for Team Slack" }));
    await user.click(screen.getByRole("button", { name: "Remove secret" }));
    expect(callsTo("DELETE", `${BASE}/int-1/credential`)).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Confirm remove secret" }));
    await waitFor(() => expect(callsTo("DELETE", `${BASE}/int-1/credential`)).toHaveLength(1));
  });

  it("offers no way to remove a secret that is not there", async () => {
    const user = userEvent.setup();
    routeApi({ [LIST]: page([integration()]) });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Add secret for Team Slack" }));
    expect(screen.queryByRole("button", { name: "Remove secret" })).not.toBeInTheDocument();
  });
});

describe("changing an integration", () => {
  it("disables and re-enables it", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([integration()]),
      [`PATCH ${BASE}/int-1`]: integration({ status: "disabled" }),
    });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Disable Team Slack" }));
    await waitFor(() => expect(callsTo("PATCH", `${BASE}/int-1`)).toHaveLength(1));
    const [, options] = callsTo("PATCH", `${BASE}/int-1`)[0] as [string, { body: unknown }];
    expect(options.body).toEqual({ status: "disabled" });
  });

  it("offers Enable for a disabled integration", async () => {
    routeApi({ [LIST]: page([integration({ status: "disabled" })]) });
    renderAs("admin");
    expect(await screen.findByRole("button", { name: "Enable Team Slack" })).toBeInTheDocument();
    expect(screen.getByText("Disabled")).toBeInTheDocument();
  });

  it("edits the name and settings without touching the secret", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([withSecret()]),
      [`PATCH ${BASE}/int-1`]: withSecret(),
    });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Edit settings of Team Slack" }));
    expect(screen.queryByLabelText(/Secret/)).not.toBeInTheDocument();
    const channels = screen.getByLabelText("Allowed channels");
    expect(channels).toHaveValue("C0123456789");
    await user.clear(channels);
    await user.type(channels, "C0AAAAAAAAA{enter}C0BBBBBBBBB");
    await user.click(screen.getByRole("button", { name: "Save settings" }));
    await waitFor(() => expect(callsTo("PATCH", `${BASE}/int-1`)).toHaveLength(1));
    const [, options] = callsTo("PATCH", `${BASE}/int-1`)[0] as [string, { body: unknown }];
    expect(options.body).toEqual({
      name: "Team Slack",
      config: { allowed_channels: ["C0AAAAAAAAA", "C0BBBBBBBBB"] },
    });
  });

  it("deletes only after confirmation", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([withSecret()]),
      [`DELETE ${BASE}/int-1`]: undefined,
    });
    renderAs("owner");
    await user.click(await screen.findByRole("button", { name: "Delete Team Slack" }));
    expect(screen.getByText(/Delete “Team Slack” and its secret/)).toBeInTheDocument();
    expect(callsTo("DELETE", `${BASE}/int-1`)).toHaveLength(0);
    await user.click(screen.getByRole("button", { name: "Confirm delete" }));
    await waitFor(() => expect(callsTo("DELETE", `${BASE}/int-1`)).toHaveLength(1));
  });

  it("can back out of deleting", async () => {
    const user = userEvent.setup();
    routeApi({ [LIST]: page([integration()]) });
    renderAs("owner");
    await user.click(await screen.findByRole("button", { name: "Delete Team Slack" }));
    const card = screen.getByText(/Delete “Team Slack”/).closest("li") as HTMLElement;
    await user.click(within(card).getByRole("button", { name: "Cancel" }));
    expect(screen.queryByText(/Delete “Team Slack”/)).not.toBeInTheDocument();
    expect(callsTo("DELETE", `${BASE}/int-1`)).toHaveLength(0);
  });
});

describe("AI providers", () => {
  const KEY = "AIza-SUPER-SECRET";
  const TEST = `GET ${BASE}/ai-1/models`;

  it("are listed apart from other services", async () => {
    routeApi({ [LIST]: page([aiConnection(), withSecret()]) });
    renderAs("admin");
    const ai = await screen.findByRole("region", { name: "AI providers" });
    const other = screen.getByRole("region", { name: "Other services" });
    expect(await within(ai).findByText("Our Gemini")).toBeInTheDocument();
    expect(within(ai).queryByText("Team Slack")).not.toBeInTheDocument();
    expect(within(other).getByText("Team Slack")).toBeInTheDocument();
  });

  it("are connected by pasting a key", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([]),
      [`POST ${BASE}`]: aiConnection(),
    });
    renderAs("owner");
    await user.click(await screen.findByRole("button", { name: "Connect an AI provider" }));
    expect(screen.getByLabelText("Name")).toHaveValue("Google Gemini");
    expect(screen.getByRole("link", { name: "Google AI Studio" })).toHaveAttribute(
      "href",
      "https://aistudio.google.com/apikey",
    );
    expect(screen.getByText(/Free plans may let the provider use what is sent/)).toBeVisible();

    // Without a key there is nothing to connect.
    await user.click(screen.getByRole("button", { name: "Connect" }));
    expect(screen.getByText("Paste your key.")).toBeInTheDocument();
    expect(callsTo("POST", BASE)).toHaveLength(0);

    const box = screen.getByLabelText("API key");
    expect(box).toHaveAttribute("type", "password");
    await user.type(box, KEY);
    await user.click(screen.getByRole("button", { name: "Connect" }));
    await waitFor(() => expect(callsTo("POST", BASE)).toHaveLength(1));
    const [, created] = callsTo("POST", BASE)[0] as [string, { body: unknown }];
    expect(created.body).toEqual({
      provider: "gemini",
      name: "Google Gemini",
      config: {},
      secret: KEY,
    });
    await waitFor(() => expect(screen.queryByLabelText("API key")).not.toBeInTheDocument());
    expect(document.body.textContent).not.toContain(KEY);
  });

  describe("when the name is taken", () => {
    const taken = apiError(409, "integration_name_taken", "You already have one of this type.");
    const named = { name: "Google Gemini" };

    async function connectAgain(existing: Integration) {
      const user = userEvent.setup();
      routeApi({
        [LIST]: page([existing]),
        [`POST ${BASE}`]: taken,
        [`PUT ${BASE}/ai-1/credential`]: aiConnection(named),
      });
      renderAs("owner");
      await user.click(await screen.findByRole("button", { name: "Connect an AI provider" }));
      await user.type(screen.getByLabelText("API key"), KEY);
      await user.click(screen.getByRole("button", { name: "Connect" }));
      await screen.findByText("You already have one of this type.");
      return user;
    }

    it("offers to finish the connection that has no key yet", async () => {
      const user = await connectAgain(aiConnection({ ...named, has_credential: false }));
      await user.type(screen.getByLabelText("API key"), "-fixed"); // corrected after the error
      await user.click(screen.getByRole("button", { name: "Save this key in “Google Gemini”" }));
      await waitFor(() => expect(callsTo("PUT", `${BASE}/ai-1/credential`)).toHaveLength(1));
      const [, saved] = callsTo("PUT", `${BASE}/ai-1/credential`)[0] as [string, { body: unknown }];
      expect(saved.body).toEqual({ secret: `${KEY}-fixed` });
      await waitFor(() => expect(screen.queryByLabelText("API key")).not.toBeInTheDocument());
    });

    it("never offers to overwrite a key that is already saved", async () => {
      await connectAgain(aiConnection(named));
      expect(screen.queryByRole("button", { name: /Save this key in/ })).not.toBeInTheDocument();
    });

    it("stops offering it once another name is typed", async () => {
      const user = await connectAgain(aiConnection({ ...named, has_credential: false }));
      await user.type(screen.getByLabelText("Name"), " 2");
      expect(screen.queryByRole("button", { name: /Save this key in/ })).not.toBeInTheDocument();
    });
  });

  it("can be tested", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([aiConnection()]),
      [TEST]: { models: [{ id: "gemini-a", name: "Gemini A" }] },
    });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Test Our Gemini" }));
    expect(await screen.findByText("The key works. It can use 1 model.")).toBeInTheDocument();
  });

  it("say why a test failed", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([aiConnection()]),
      [TEST]: apiError(422, "ai_connection_failed", "The AI provider rejected the key."),
    });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Test Our Gemini" }));
    expect(await screen.findByText("The AI provider rejected the key.")).toBeInTheDocument();
    expect(screen.queryByText(/The key works/)).not.toBeInTheDocument();
  });

  it("offer no test without a key", async () => {
    routeApi({ [LIST]: page([aiConnection({ has_credential: false })]) });
    renderAs("admin");
    await screen.findByText("Our Gemini");
    expect(screen.queryByRole("button", { name: "Test Our Gemini" })).not.toBeInTheDocument();
    expect(screen.getByText("Agents cannot use it until a key is saved.")).toBeInTheDocument();
  });

  it("warn what deleting one does", async () => {
    const user = userEvent.setup();
    routeApi({ [LIST]: page([aiConnection()]) });
    renderAs("admin");
    await user.click(await screen.findByRole("button", { name: "Delete Our Gemini" }));
    expect(screen.getByText(/Agents that use it stop working/)).toBeInTheDocument();
  });

  it("can be any of several companies, each with its own key page", async () => {
    const user = userEvent.setup();
    routeApi({ [LIST]: page([]) });
    renderAs("owner");
    await user.click(await screen.findByRole("button", { name: "Connect an AI provider" }));
    const provider = screen.getByLabelText("Provider");
    expect(within(provider).getAllByRole("option")).toHaveLength(6);
    expect(screen.queryByText(/is new in Ackgate/)).not.toBeInTheDocument();

    await user.selectOptions(provider, "openrouter");
    expect(screen.getByLabelText("Name")).toHaveValue("OpenRouter");
    expect(screen.getByRole("link", { name: "OpenRouter" })).toHaveAttribute(
      "href",
      "https://openrouter.ai/settings/keys",
    );
    expect(screen.getByText(/OpenRouter is new in Ackgate/)).toBeInTheDocument();

    // A name somebody typed is kept.
    await user.clear(screen.getByLabelText("Name"));
    await user.type(screen.getByLabelText("Name"), "Mine");
    await user.selectOptions(provider, "groq");
    expect(screen.getByLabelText("Name")).toHaveValue("Mine");
  });

  it("can be any service by address", async () => {
    const user = userEvent.setup();
    routeApi({
      [LIST]: page([]),
      [`POST ${BASE}`]: aiConnection({ provider: "custom_ai" }),
    });
    renderAs("owner");
    await user.click(await screen.findByRole("button", { name: "Connect an AI provider" }));
    await user.selectOptions(screen.getByLabelText("Provider"), "custom_ai");
    await user.type(screen.getByLabelText("API key"), KEY);
    await user.click(screen.getByRole("button", { name: "Connect" }));
    expect(screen.getByText("Enter the service's address.")).toBeInTheDocument();
    expect(callsTo("POST", BASE)).toHaveLength(0);

    await user.type(screen.getByLabelText("Address"), "https://ai.example.com/v1");
    await user.click(screen.getByRole("button", { name: "Connect" }));
    await waitFor(() => expect(callsTo("POST", BASE)).toHaveLength(1));
    const [, created] = callsTo("POST", BASE)[0] as [string, { body: unknown }];
    expect(created.body).toEqual({
      provider: "custom_ai",
      name: "Another service",
      config: { base_url: "https://ai.example.com/v1" },
      secret: KEY,
    });
  });

  it("keep their address while a key is saved", async () => {
    const user = userEvent.setup();
    const config = { base_url: "https://ai.example.com/v1" };
    routeApi({ [LIST]: page([aiConnection({ provider: "custom_ai", config })]) });
    renderAs("admin");
    expect(await screen.findByText(/https:\/\/ai.example.com\/v1/)).toBeInTheDocument();
    await user.click(screen.getByRole("button", { name: "Edit settings of Our Gemini" }));
    expect(screen.getByLabelText("Address")).toBeDisabled();
    expect(screen.getByText(/Remove the saved key to change the address/)).toBeInTheDocument();
  });
});

describe("the way back after connecting something", () => {
  it.each([
    ["setup=1", "Back to setting up your first agent", "/orgs/org-1"],
    [
      "starter=announcement",
      "Back to Announcement writer",
      "/orgs/org-1/agents/new?starter=announcement",
    ],
  ])("is offered for ?%s", async (search, label, href) => {
    nav.search = new URLSearchParams(search);
    routeApi({ [LIST]: page([]) });
    renderAs("owner");
    expect(await screen.findByRole("link", { name: label })).toHaveAttribute("href", href);
  });

  it.each(["", "starter=//evil.example"])("is not offered for ?%s", async (search) => {
    nav.search = new URLSearchParams(search);
    routeApi({ [LIST]: page([]) });
    renderAs("owner");
    await screen.findByText(/No AI provider is connected yet/);
    expect(screen.queryByRole("link", { name: /^Back to/ })).not.toBeInTheDocument();
  });
});
