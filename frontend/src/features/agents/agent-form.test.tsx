import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AgentForm } from "@/features/agents/agent-form";
import {
  emptyFormValues,
  valuesFromAgent,
  type AgentFormValues,
} from "@/features/agents/agent-form-model";
import { apiError, apiFetch, routeApi } from "@/test/api-mock";
import {
  agent,
  AI_STATUS,
  aiConnection,
  CATALOG,
  CATALOG_WITH_HTTP,
  NOTHING_CONNECTED,
  OWN_KEY,
  pageOf,
  PLATFORM_KEY,
  SLACK_SEND,
  version,
  CALCULATOR,
  HTTP_GET,
} from "@/test/agents";
import type { Integration, ModelChoice } from "@/lib/api/types";
import { resetAuth } from "@/test/auth-mock";
import { renderWithQuery } from "@/test/render";

vi.mock("next/navigation", async () => (await import("@/test/next-navigation")).navigationMock);
vi.mock(
  "@/features/auth/auth-provider",
  async () => (await import("@/test/auth-mock")).authProviderMock,
);
vi.mock("@/lib/api-client", async (importOriginal) =>
  (await import("@/test/api-mock")).apiClientFactory(importOriginal),
);

const onSubmit = vi.fn<(values: AgentFormValues) => void>();

function renderForm(props: Partial<React.ComponentProps<typeof AgentForm>> = {}) {
  return renderWithQuery(
    <AgentForm
      mode="create"
      orgId="org-1"
      initial={emptyFormValues()}
      submitLabel="Create agent"
      submittingLabel="Creating…"
      submitting={false}
      error={null}
      cancelHref="/orgs/org-1/agents"
      onSubmit={onSubmit}
      {...props}
    />,
  );
}

beforeEach(() => {
  resetAuth();
  apiFetch.mockReset();
  onSubmit.mockReset();
  routeApi({
    "GET /tools": CATALOG,
    [AI_STATUS]: PLATFORM_KEY,
    "GET /organizations/org-1/integrations": pageOf([]),
  });
});

async function fillBasics(user: ReturnType<typeof userEvent.setup>) {
  await user.type(screen.getByLabelText("Name"), "Math helper");
  await user.type(screen.getByLabelText("Instructions"), "You help with maths.");
}

describe("AgentForm", () => {
  it("shows the catalog and marks sensitive tools", async () => {
    renderForm();
    expect(await screen.findByRole("checkbox", { name: "Calculator" })).not.toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Current time" })).toBeInTheDocument();
    const sensitive = screen.getByRole("checkbox", { name: "Send Slack message" });
    expect(
      within(sensitive.closest("li") as HTMLElement).getByText("Sensitive"),
    ).toBeInTheDocument();
  });

  it("only offers an approval switch for tools that are ticked", async () => {
    renderForm();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("checkbox", { name: "Calculator" }));
    const approval = screen.getByRole("checkbox", { name: "Require approval for Calculator" });
    expect(approval).not.toBeChecked();
    expect(approval).toBeEnabled();
    expect(
      screen.queryByRole("checkbox", { name: "Require approval for Current time" }),
    ).not.toBeInTheDocument();

    await user.click(screen.getByRole("checkbox", { name: "Calculator" }));
    expect(
      screen.queryByRole("checkbox", { name: "Require approval for Calculator" }),
    ).not.toBeInTheDocument();
  });

  it("always requires approval for a sensitive tool, and says so", async () => {
    renderForm();
    const user = userEvent.setup();
    await user.click(await screen.findByRole("checkbox", { name: "Send Slack message" }));
    const approval = screen.getByRole("checkbox", {
      name: "Require approval for Send Slack message",
    });
    expect(approval).toBeChecked();
    expect(approval).toBeDisabled();
    expect(screen.getByText("(always, for sensitive tools)")).toBeInTheDocument();
  });

  it("explains that a run waits for a person when a tool needs approval", async () => {
    renderForm();
    expect(
      await screen.findByText(/the run pauses until someone approves or rejects it/),
    ).toBeInTheDocument();
    expect(screen.queryByText(/not available yet/)).not.toBeInTheDocument();
  });

  it("submits the values the user entered", async () => {
    renderForm();
    const user = userEvent.setup();
    await fillBasics(user);
    await user.click(await screen.findByRole("checkbox", { name: "Calculator" }));
    await user.click(screen.getByRole("checkbox", { name: "Require approval for Calculator" }));
    await user.click(screen.getByRole("checkbox", { name: "Send Slack message" }));
    await user.clear(screen.getByLabelText("Model calls per run"));
    await user.type(screen.getByLabelText("Model calls per run"), "4");
    expect(screen.getByLabelText("Tool calls per run")).toHaveValue("20");
    await user.clear(screen.getByLabelText("Tool calls per run"));
    await user.type(screen.getByLabelText("Tool calls per run"), "6");
    await user.click(screen.getByRole("button", { name: "Create agent" }));

    expect(onSubmit).toHaveBeenCalledTimes(1);
    const values = onSubmit.mock.calls[0][0];
    expect(values).toMatchObject({
      name: "Math helper",
      instructions: "You help with maths.",
      model: "gemini-3.5-flash-lite",
      maxIterations: "4",
      maxToolCalls: "6",
    });
    expect(values.tools).toEqual([
      {
        toolKey: "utility.calculate",
        requiresApproval: true,
        maxAttempts: 1,
        config: {},
        provider: null,
      },
      {
        toolKey: "slack.send_message",
        requiresApproval: true,
        maxAttempts: 1,
        config: {},
        provider: null,
      },
    ]);
  });

  it("blocks an invalid form and points at every problem", async () => {
    renderForm();
    const user = userEvent.setup();
    await screen.findByRole("checkbox", { name: "Calculator" });
    await user.clear(screen.getByLabelText("Model"));
    await user.clear(screen.getByLabelText("Model calls per run"));
    await user.type(screen.getByLabelText("Model calls per run"), "99");
    await user.clear(screen.getByLabelText("Tool calls per run"));
    await user.type(screen.getByLabelText("Tool calls per run"), "500");
    await user.click(screen.getByRole("button", { name: "Create agent" }));

    expect(onSubmit).not.toHaveBeenCalled();
    expect(screen.getByText("Fix the highlighted fields and try again.")).toBeInTheDocument();
    expect(screen.getByLabelText("Name")).toHaveAccessibleDescription("Use at least 2 characters.");
    expect(screen.getByLabelText("Instructions")).toHaveAttribute("aria-invalid", "true");
    expect(screen.getByText("Enter a model name.")).toBeInTheDocument();
    expect(screen.getByText("Use a number from 1 to 25.")).toBeInTheDocument();
    expect(screen.getByText("Use a number from 1 to 100.")).toBeInTheDocument();
  });

  it("starts on a finished model but accepts any valid name", async () => {
    renderForm();
    await screen.findByRole("checkbox", { name: "Calculator" });
    expect(screen.getByLabelText("Model")).toHaveValue("gemini-3.5-flash-lite");

    const user = userEvent.setup();
    await fillBasics(user);
    await user.clear(screen.getByLabelText("Model"));
    await user.type(screen.getByLabelText("Model"), "gemini-future-model-9");
    await user.click(screen.getByRole("button", { name: "Create agent" }));
    expect(onSubmit.mock.calls[0][0].model).toBe("gemini-future-model-9");
  });

  it("hides the change note when creating and shows it when editing", async () => {
    const { unmount } = renderForm();
    expect(screen.queryByLabelText("What changed? (optional)")).not.toBeInTheDocument();
    unmount();

    renderForm({ mode: "edit", submitLabel: "Save changes" });
    expect(screen.getByLabelText("What changed? (optional)")).toBeInTheDocument();
  });

  it("starts from the agent's saved settings when editing", async () => {
    const saved = agent({
      current_version: version(3, {
        system_instructions: "Be precise.",
        objectives: "Never guess.",
        model_params: { max_output_tokens: 512 },
        limits: {
          max_iterations: 3,
          timeout_seconds: 30,
          max_total_tokens: 9_000,
          cost_budget_usd: 0.5,
        },
        tools: [
          {
            tool_key: "utility.calculate",
            name: "Calculator",
            description: "d",
            provider: null,
            is_sensitive: false,
            requires_approval: true,
            max_attempts: 1,
            config: {},
          },
        ],
      }),
    });
    renderForm({ mode: "edit", initial: valuesFromAgent(saved), submitLabel: "Save changes" });
    expect(screen.getByLabelText("Name")).toHaveValue("Math helper");
    expect(screen.getByLabelText("Instructions")).toHaveValue("Be precise.");
    expect(screen.getByLabelText("Objectives (optional)")).toHaveValue("Never guess.");
    expect(screen.getByLabelText("Model calls per run")).toHaveValue("3");
    expect(screen.getByLabelText("Cost budget in US dollars (optional)")).toHaveValue("0.5");
    expect(screen.getByLabelText("Maximum reply length in tokens (optional)")).toHaveValue("512");
    expect(await screen.findByRole("checkbox", { name: "Calculator" })).toBeChecked();
    expect(screen.getByRole("checkbox", { name: "Require approval for Calculator" })).toBeChecked();
  });

  it("disables the button while saving and shows the server's error", async () => {
    renderForm({
      submitting: true,
      error: apiError(409, "agent_name_taken", "An agent with that name already exists."),
    });
    expect(screen.getByRole("button", { name: "Creating…" })).toBeDisabled();
    expect(screen.getByText("An agent with that name already exists.")).toBeInTheDocument();
  });

  it("links Cancel back to where the user came from", () => {
    renderForm();
    expect(screen.getByRole("link", { name: "Cancel" })).toHaveAttribute(
      "href",
      "/orgs/org-1/agents",
    );
  });

  it("says so when the tool catalog cannot be loaded", async () => {
    routeApi({ "GET /tools": apiError(500, "boom", "The server had a problem.") });
    renderForm();
    await waitFor(() => expect(screen.getByText("The server had a problem.")).toBeInTheDocument());
  });

  describe("tools that need an integration", () => {
    const stored = (overrides: Partial<Integration>): Integration => ({
      id: "int-1",
      provider: "http",
      name: "Weather API",
      status: "active",
      config: { allowed_hosts: ["api.example.com"] },
      has_credential: true,
      credential_set_by_id: null,
      credential_set_by_name: null,
      credential_updated_at: null,
      created_at: "2026-11-16T00:00:00Z",
      updated_at: "2026-11-16T00:00:00Z",
      ...overrides,
    });
    const LIST = "GET /organizations/org-1/integrations";

    function withIntegrations(items: Integration[]) {
      routeApi({
        "GET /tools": CATALOG_WITH_HTTP,
        [AI_STATUS]: PLATFORM_KEY,
        [LIST]: pageOf(items),
      });
    }

    it("offers only active integrations of the right type, with what they allow", async () => {
      withIntegrations([
        stored({ id: "int-1", name: "Weather API" }),
        stored({ id: "int-2", name: "Old API", status: "disabled" }),
        stored({ id: "int-3", name: "Team Slack", provider: "slack", config: {} }),
        stored({ id: "int-4", name: "Maps API", config: { allowed_hosts: ["maps.example.com"] } }),
      ]);
      const user = userEvent.setup();
      renderForm();
      await user.click(await screen.findByRole("checkbox", { name: "HTTP GET" }));
      const choice = await screen.findByLabelText("Integration for HTTP GET");
      const names = within(choice)
        .getAllByRole("option")
        .map((option) => option.textContent);
      expect(names).toEqual(["Choose an integration…", "Weather API", "Maps API"]);
      await user.selectOptions(choice, "int-4");
      expect(screen.getByText("Allowed hosts: maps.example.com")).toBeInTheDocument();
    });

    it("chooses the integration for you when only one fits", async () => {
      withIntegrations([stored({})]);
      const user = userEvent.setup();
      renderForm();
      await screen.findByRole("checkbox", { name: "HTTP GET" });
      await user.click(screen.getByRole("checkbox", { name: "HTTP GET" }));
      const choice = await screen.findByLabelText("Integration for HTTP GET");
      await waitFor(() => expect(choice).toHaveValue("int-1"));
      await fillBasics(user);
      await user.click(screen.getByRole("button", { name: "Create agent" }));
      expect(onSubmit.mock.calls[0]?.[0].tools).toEqual([
        {
          toolKey: "http.get",
          requiresApproval: false,
          maxAttempts: 1,
          config: { integration_id: "int-1" },
          provider: "http",
        },
      ]);
    });

    it("lets a tool that only reads be tried again, and remembers the choice", async () => {
      withIntegrations([stored({})]);
      const user = userEvent.setup();
      renderForm();
      await user.click(await screen.findByRole("checkbox", { name: "HTTP GET" }));
      const tries = screen.getByLabelText("If HTTP GET fails for a temporary reason");
      expect(tries).toHaveValue("1");
      await user.selectOptions(tries, "Try up to 3 times");
      await fillBasics(user);
      await user.click(screen.getByRole("button", { name: "Create agent" }));
      expect(onSubmit.mock.calls[0]?.[0].tools[0]?.maxAttempts).toBe(3);
    });

    it("offers no tries for a tool that needs approval or never leaves the platform", async () => {
      withIntegrations([stored({})]);
      const user = userEvent.setup();
      renderForm();
      await user.click(await screen.findByRole("checkbox", { name: "HTTP GET" }));
      expect(screen.getByLabelText(/fails for a temporary reason/)).toBeInTheDocument();
      await user.click(screen.getByRole("checkbox", { name: "Require approval for HTTP GET" }));
      await user.click(screen.getByRole("checkbox", { name: "Calculator" }));
      expect(screen.queryByLabelText(/fails for a temporary reason/)).not.toBeInTheDocument();
    });

    it("blocks saving until an integration is chosen when there are several", async () => {
      withIntegrations([stored({ id: "int-1" }), stored({ id: "int-2", name: "Maps API" })]);
      const user = userEvent.setup();
      renderForm();
      await screen.findByRole("checkbox", { name: "HTTP GET" });
      await user.click(screen.getByRole("checkbox", { name: "HTTP GET" }));
      const choice = await screen.findByLabelText("Integration for HTTP GET");
      expect(choice).toHaveValue("");
      await fillBasics(user);
      await user.click(screen.getByRole("button", { name: "Create agent" }));
      expect(await screen.findByText(/Choose an integration for each tool/)).toBeInTheDocument();
      expect(onSubmit).not.toHaveBeenCalled();

      await user.selectOptions(choice, "int-2");
      await user.click(screen.getByRole("button", { name: "Create agent" }));
      expect(onSubmit.mock.calls[0]?.[0].tools[0]?.config).toEqual({ integration_id: "int-2" });
    });

    it("points to the Integrations tab when there is nothing to choose", async () => {
      withIntegrations([stored({ id: "int-3", provider: "slack", config: {} })]);
      const user = userEvent.setup();
      renderForm();
      await screen.findByRole("checkbox", { name: "HTTP GET" });
      await user.click(screen.getByRole("checkbox", { name: "HTTP GET" }));
      expect(await screen.findByText(/No active HTTP \/ API integration yet/)).toBeInTheDocument();
      expect(screen.getByRole("link", { name: "Integrations tab" })).toHaveAttribute(
        "href",
        "/orgs/org-1/integrations",
      );
      await fillBasics(user);
      await user.click(screen.getByRole("button", { name: "Create agent" }));
      expect(onSubmit).not.toHaveBeenCalled();
    });

    it("warns when an agent's chosen integration has since been disabled or deleted", async () => {
      withIntegrations([stored({ id: "int-1", status: "disabled" })]);
      const saved = agent({
        current_version: version(2, {
          tools: [
            {
              tool_key: "http.get",
              name: "HTTP GET",
              description: "d",
              provider: "http",
              is_sensitive: false,
              requires_approval: false,
              max_attempts: 1,
              config: { integration_id: "int-1" },
            },
          ],
        }),
      });
      renderForm({ mode: "edit", initial: valuesFromAgent(saved), submitLabel: "Save changes" });
      expect(await screen.findByText(/chosen earlier is disabled or deleted/)).toBeInTheDocument();
    });

    it("offers Slack integrations for the Slack tool, with their allowed channels", async () => {
      routeApi({
        "GET /tools": [CALCULATOR, HTTP_GET, SLACK_SEND],
        [LIST]: pageOf([
          stored({ id: "int-1", name: "Weather API" }),
          stored({
            id: "int-5",
            provider: "slack",
            name: "Team Slack",
            config: { allowed_channels: ["C0123456789"] },
          }),
          stored({
            id: "int-6",
            provider: "slack",
            name: "Ops Slack",
            config: { allowed_channels: ["C0999999999", "G0888888888"] },
          }),
        ]),
      });
      const user = userEvent.setup();
      renderForm();
      await user.click(await screen.findByRole("checkbox", { name: "Send Slack message" }));
      const choice = await screen.findByLabelText("Integration for Send Slack message");
      expect(
        within(choice)
          .getAllByRole("option")
          .map((option) => option.textContent),
      ).toEqual(["Choose an integration…", "Team Slack", "Ops Slack"]);
      await user.selectOptions(choice, "int-6");
      expect(screen.getByText("Allowed channels: C0999999999, G0888888888")).toBeInTheDocument();
      const approval = screen.getByRole("checkbox", {
        name: "Require approval for Send Slack message",
      });
      expect(approval).toBeChecked();
      expect(approval).toBeDisabled();
    });

    it("keeps the approval switch locked on for the write tool", async () => {
      withIntegrations([stored({})]);
      const user = userEvent.setup();
      renderForm();
      await screen.findByRole("checkbox", { name: "HTTP request (changes data)" });
      await user.click(screen.getByRole("checkbox", { name: "HTTP request (changes data)" }));
      const approval = await screen.findByRole("checkbox", {
        name: "Require approval for HTTP request (changes data)",
      });
      expect(approval).toBeChecked();
      expect(approval).toBeDisabled();
    });
  });
});

describe("choosing the AI provider", () => {
  const INTEGRATIONS = "GET /organizations/org-1/integrations";
  const MODELS = "GET /organizations/org-1/integrations/ai-1/models";
  const model = (id: string, more: Partial<ModelChoice> = {}): ModelChoice => ({
    id,
    name: `Name of ${id}`,
    recommended: false,
    preview: false,
    ...more,
  });
  const listed = {
    models: [
      model("gemini-a", { recommended: true }),
      model("gemini-b"),
      model("gemini-c-preview", { preview: true }),
    ],
  };
  const openList = (user: ReturnType<typeof userEvent.setup>) =>
    user.click(screen.getByRole("button", { name: /Choose from \d+ models?/ }));
  const offered = () =>
    within(screen.getByRole("region", { name: "Models" }))
      .getAllByRole("listitem")
      .map((item) => item.querySelector("code")?.textContent);

  it("offers this server's key and every usable connection", async () => {
    routeApi({
      "GET /tools": CATALOG,
      [AI_STATUS]: PLATFORM_KEY,
      [INTEGRATIONS]: pageOf([
        aiConnection(),
        aiConnection({ id: "ai-2", name: "Off", status: "disabled" }),
        aiConnection({ id: "ai-3", name: "No key", has_credential: false }),
        aiConnection({ id: "web", name: "Weather", provider: "http" }),
      ]),
      [MODELS]: listed,
    });
    renderForm();
    const provider = await screen.findByLabelText("AI provider");
    expect(
      within(provider)
        .getAllByRole("option")
        .map((option) => option.textContent),
    ).toEqual(["This server's Gemini key", "Our Gemini (Google Gemini)"]);

    const user = userEvent.setup();
    await user.selectOptions(provider, "ai-1");
    // It starts on the recommended model that this key can really use.
    await waitFor(() => expect(screen.getByLabelText("Model")).toHaveValue("gemini-a"));
    await fillBasics(user);
    await user.click(screen.getByRole("button", { name: "Create agent" }));
    expect(onSubmit.mock.calls[0][0].connectionId).toBe("ai-1");
  });

  it("chooses the only connection when the server shares no key", async () => {
    routeApi({
      "GET /tools": CATALOG,
      [AI_STATUS]: OWN_KEY,
      [INTEGRATIONS]: pageOf([aiConnection()]),
      [MODELS]: listed,
    });
    renderForm();
    expect(await screen.findByLabelText("AI provider")).toHaveValue("ai-1");
    expect(screen.queryByText(/This server's Gemini key/)).not.toBeInTheDocument();
    const user = userEvent.setup();
    await fillBasics(user);
    await user.click(screen.getByRole("button", { name: "Create agent" }));
    expect(onSubmit.mock.calls[0][0].connectionId).toBe("ai-1");
  });

  it("says where to connect one when there is none, and still lets the agent be saved", async () => {
    routeApi({
      "GET /tools": CATALOG,
      [AI_STATUS]: NOTHING_CONNECTED,
      [INTEGRATIONS]: pageOf([]),
    });
    renderForm();
    expect(await screen.findByText(/Connect an AI provider to run agents/)).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Integrations tab" })).toHaveAttribute(
      "href",
      "/orgs/org-1/integrations",
    );
    const user = userEvent.setup();
    await fillBasics(user);
    await user.click(screen.getByRole("button", { name: "Create agent" }));
    expect(onSubmit.mock.calls[0][0].connectionId).toBeNull();
  });

  it("asks for another one when the agent's connection was deleted", async () => {
    routeApi({
      "GET /tools": CATALOG,
      [AI_STATUS]: PLATFORM_KEY,
      [INTEGRATIONS]: pageOf([aiConnection()]),
      [MODELS]: listed,
    });
    renderForm({
      mode: "edit",
      submitLabel: "Save changes",
      initial: valuesFromAgent(
        agent({ current_version: version(1, { uses_connection: true, connection_id: null }) }),
      ),
    });
    const provider = await screen.findByLabelText("AI provider");
    expect(provider).toHaveValue("");
    expect(
      screen.getByText("The AI connection this agent used was deleted. Choose another."),
    ).toBeInTheDocument();
    const user = userEvent.setup();
    await user.click(screen.getByRole("button", { name: "Save changes" }));
    expect(screen.getByText("Choose an AI provider.")).toBeInTheDocument();
    expect(onSubmit).not.toHaveBeenCalled();
  });

  it("says when the chosen connection is disabled", async () => {
    routeApi({
      "GET /tools": CATALOG,
      [AI_STATUS]: PLATFORM_KEY,
      [INTEGRATIONS]: pageOf([aiConnection({ status: "disabled" })]),
      [MODELS]: apiError(422, "ai_connection_failed", "“Our Gemini” is disabled."),
    });
    renderForm({ initial: { ...emptyFormValues(), connectionId: "ai-1" } });
    expect(
      await screen.findByText(/The AI connection chosen earlier cannot be used right now/),
    ).toBeInTheDocument();
  });

  it("falls back to suggestions, and says why, when the models cannot be listed", async () => {
    routeApi({
      "GET /tools": CATALOG,
      [AI_STATUS]: OWN_KEY,
      [INTEGRATIONS]: pageOf([aiConnection()]),
      [MODELS]: apiError(422, "ai_connection_failed", "The AI provider could not be reached."),
    });
    renderForm();
    expect(await screen.findByText(/The AI provider could not be reached/)).toBeInTheDocument();
    expect(screen.getByLabelText("Model")).toHaveValue("gemini-3.5-flash-lite");
    await openList(userEvent.setup());
    expect(offered()).toContain("gemini-3.6-flash");
  });

  it("starts with an empty model for another provider and sends that provider", async () => {
    routeApi({
      "GET /tools": CATALOG,
      [AI_STATUS]: PLATFORM_KEY,
      [INTEGRATIONS]: pageOf([aiConnection({ provider: "groq", name: "Our Groq" })]),
      [MODELS]: { models: [model("llama-x")] },
    });
    renderForm();
    const user = userEvent.setup();
    const provider = await screen.findByLabelText("AI provider");
    const box = screen.getByLabelText("Model");
    expect(box).toHaveValue("gemini-3.5-flash-lite");
    await user.selectOptions(provider, "ai-1");
    expect(await screen.findByText(/Choose a model from the list/)).toBeInTheDocument();
    expect(box).toHaveValue(""); // nothing is recommended, so nothing is picked for the person
    await fillBasics(user);
    await user.click(screen.getByRole("button", { name: "Create agent" }));
    expect(onSubmit).not.toHaveBeenCalled(); // a model must be named first

    await openList(user);
    await user.click(screen.getByRole("button", { name: /llama-x/ }));
    await user.selectOptions(provider, "platform");
    expect(box).toHaveValue("gemini-3.5-flash-lite");
    await user.selectOptions(provider, "ai-1");
    expect(box).toHaveValue("llama-x"); // switching back loses nothing
    await user.click(screen.getByRole("button", { name: "Create agent" }));
    expect(onSubmit.mock.calls[0][0]).toMatchObject({
      provider: "groq",
      connectionId: "ai-1",
      model: "llama-x",
    });
  });

  it("suggests no Gemini models for another provider whose list failed to load", async () => {
    routeApi({
      "GET /tools": CATALOG,
      [AI_STATUS]: OWN_KEY,
      [INTEGRATIONS]: pageOf([aiConnection({ provider: "deepseek" })]),
      [MODELS]: apiError(422, "ai_connection_failed", "The AI provider could not be reached."),
    });
    renderForm();
    expect(await screen.findByText(/The AI provider could not be reached/)).toBeInTheDocument();
    expect(screen.getByLabelText("Model")).toHaveValue("");
    expect(screen.queryByRole("button", { name: /Choose from/ })).not.toBeInTheDocument();
  });

  describe("the model list", () => {
    async function open(models: ModelChoice[] = listed.models) {
      routeApi({
        "GET /tools": CATALOG,
        [AI_STATUS]: OWN_KEY,
        [INTEGRATIONS]: pageOf([aiConnection()]),
        [MODELS]: { models },
      });
      renderForm();
      const user = userEvent.setup();
      await screen.findByRole("button", { name: /Choose from/ });
      await openList(user);
      return user;
    }

    it("shows every model whatever is in the box, recommended ones apart", async () => {
      await open();
      expect(offered()).toEqual(["gemini-a", "gemini-b", "gemini-c-preview"]);
      const recommended = screen.getByRole("list", { name: "Recommended" });
      expect(within(recommended).getAllByRole("listitem")).toHaveLength(1);
      const others = screen.getByRole("list", { name: "Everything else your key can use" });
      expect(within(others).getAllByText("Preview")).toHaveLength(1);
    });

    it("offers nothing until it is known which key the agent uses", async () => {
      routeApi({
        "GET /tools": CATALOG,
        [AI_STATUS]: OWN_KEY,
        [INTEGRATIONS]: pageOf([aiConnection()]),
        [MODELS]: listed,
      });
      renderForm();
      expect(screen.queryByRole("button", { name: /Choose from/ })).not.toBeInTheDocument();
      expect(screen.getByLabelText("Model")).toHaveValue("");
      expect(screen.getByText("Loading the models your key can use…")).toBeInTheDocument();
      await waitFor(() => expect(screen.getByLabelText("Model")).toHaveValue("gemini-a"));
    });

    it("finds a model by its id or its name", async () => {
      const user = await open();
      await user.type(screen.getByLabelText("Search models"), "NAME OF gemini-b");
      expect(offered()).toEqual(["gemini-b"]);
      await user.clear(screen.getByLabelText("Search models"));
      await user.type(screen.getByLabelText("Search models"), "nothing");
      expect(screen.getByText(/No model matches “nothing”/)).toBeInTheDocument();
    });

    it("takes the choice, closes, and warns about a preview", async () => {
      const user = await open();
      await user.click(screen.getByRole("button", { name: /gemini-c-preview/ }));
      expect(screen.getByLabelText("Model")).toHaveValue("gemini-c-preview");
      expect(screen.queryByRole("region", { name: "Models" })).not.toBeInTheDocument();
      expect(screen.getByRole("button", { name: /Choose from/ })).toHaveFocus();
      expect(screen.getByText(/It can change or be busy without notice/)).toBeInTheDocument();
    });

    it("draws a long list in part and says so", async () => {
      await open(Array.from({ length: 120 }, (_, i) => model(`m-${i}`)));
      expect(offered()).toHaveLength(50);
      expect(screen.getByText(/Showing 50 of 120/)).toBeInTheDocument();
    });
  });

  it("does not change the model of an agent that is being edited", async () => {
    routeApi({
      "GET /tools": CATALOG,
      [AI_STATUS]: OWN_KEY,
      [INTEGRATIONS]: pageOf([aiConnection()]),
      [MODELS]: listed,
    });
    const saved = version(1, { uses_connection: true, connection_id: "ai-1", model: "my-model" });
    renderForm({ mode: "edit", initial: valuesFromAgent(agent({ current_version: saved })) });
    await screen.findByRole("button", { name: /Choose from/ });
    expect(screen.getByLabelText("Model")).toHaveValue("my-model");
  });
});
