import { screen, waitFor, within } from "@testing-library/react";
import userEvent from "@testing-library/user-event";
import { beforeEach, describe, expect, it, vi } from "vitest";

import { AgentCreatePage } from "@/features/agents/agent-create-page";
import {
  AI_STATUS,
  agent,
  aiConnection,
  CALCULATOR,
  CATALOG,
  HTTP_GET,
  inOrg,
  NO_AI_CONNECTIONS,
  NOTHING_CONNECTED,
  OWN_KEY,
  pageOf,
  SLACK_SEND,
} from "@/test/agents";
import type { Integration } from "@/lib/api/types";
import { apiError, apiFetch, callsTo, routeApi } from "@/test/api-mock";
import { resetAuth } from "@/test/auth-mock";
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

const CREATE = "/organizations/org-1/agents";

beforeEach(() => {
  resetNavigation();
  resetAuth();
  apiFetch.mockReset();
});

async function fillAndSubmit() {
  const user = userEvent.setup();
  await user.type(await screen.findByLabelText("Name"), "  Math helper  ");
  await user.type(screen.getByLabelText("Description (optional)"), "Does sums.");
  await user.type(screen.getByLabelText("Instructions"), "You help with maths.");
  await user.click(await screen.findByRole("checkbox", { name: "Calculator" }));
  await user.click(screen.getByRole("button", { name: "Create agent" }));
}

describe("AgentCreatePage, from a blank agent", () => {
  beforeEach(() => {
    nav.search = new URLSearchParams("starter=blank");
  });

  it("creates the agent through the API and opens it", async () => {
    routeApi({
      "GET /tools": CATALOG,
      ...NO_AI_CONNECTIONS,
      [`POST ${CREATE}`]: agent({ id: "new-agent" }),
    });
    renderWithQuery(inOrg("developer", <AgentCreatePage />));
    await fillAndSubmit();

    await waitFor(() => expect(callsTo("POST", CREATE)).toHaveLength(1));
    expect(callsTo("POST", CREATE)[0][1]).toMatchObject({
      body: {
        name: "Math helper",
        description: "Does sums.",
        config: {
          provider: "gemini",
          connection_id: null,
          model: "gemini-3.5-flash-lite",
          system_instructions: "You help with maths.",
          objectives: null,
          model_params: { max_output_tokens: null },
          limits: {
            max_iterations: 10,
            timeout_seconds: 120,
            max_total_tokens: 50_000,
            cost_budget_usd: null,
          },
          tools: [
            {
              tool_key: "utility.calculate",
              requires_approval: false,
              max_attempts: 1,
              config: {},
            },
          ],
        },
      },
    });
    await waitFor(() => expect(router.push).toHaveBeenCalledWith("/orgs/org-1/agents/new-agent"));
  });

  it("shows the API's reason and stays on the form when the name is taken", async () => {
    routeApi({
      "GET /tools": CATALOG,
      ...NO_AI_CONNECTIONS,
      [`POST ${CREATE}`]: apiError(
        409,
        "agent_name_taken",
        "An agent with that name already exists.",
      ),
    });
    renderWithQuery(inOrg("owner", <AgentCreatePage />));
    await fillAndSubmit();
    expect(await screen.findByText("An agent with that name already exists.")).toBeInTheDocument();
    expect(router.push).not.toHaveBeenCalled();
    expect(screen.getByLabelText("Name")).toHaveValue("  Math helper  ");
  });

  it("does not call the API when the form is invalid", async () => {
    routeApi({ "GET /tools": CATALOG, ...NO_AI_CONNECTIONS });
    renderWithQuery(inOrg("owner", <AgentCreatePage />));
    await userEvent.setup().click(await screen.findByRole("button", { name: "Create agent" }));
    expect(callsTo("POST", CREATE)).toHaveLength(0);
    expect(screen.getByText("Fix the highlighted fields and try again.")).toBeInTheDocument();
  });

  it("shows members an explanation instead of the form", () => {
    routeApi({});
    renderWithQuery(inOrg("member", <AgentCreatePage />));
    expect(screen.getByText("You can view agents but not change them")).toBeInTheDocument();
    expect(screen.queryByLabelText("Name")).not.toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Back to agents" })).toHaveAttribute(
      "href",
      "/orgs/org-1/agents",
    );
    expect(apiFetch).not.toHaveBeenCalled();
  });
});

const INTEGRATIONS = "GET /organizations/org-1/integrations";
const MODELS = "GET /organizations/org-1/integrations/ai-1/models";
const choice = (id: string, recommended = false) => ({
  id,
  name: id,
  recommended,
  preview: false,
});
const slack = (overrides: Partial<Integration> = {}) =>
  aiConnection({
    id: "slack-1",
    provider: "slack",
    name: "Team Slack",
    config: { allowed_channels: ["C0123456789"] },
    ...overrides,
  });

type Sent = {
  name: string;
  config: {
    model: string;
    connection_id: string | null;
    system_instructions: string;
    tools: { tool_key: string; requires_approval: boolean; config: Record<string, unknown> }[];
  };
};
const sent = () => (callsTo("POST", CREATE)[0][1] as { body: Sent }).body;

describe("AgentCreatePage, choosing how to start", () => {
  it("offers five starters and a blank agent, and says what each one needs and stops for", () => {
    routeApi({});
    renderWithQuery(inOrg("developer", <AgentCreatePage />));
    const cards = screen.getAllByRole("listitem", { name: /./ });
    expect(cards).toHaveLength(5);
    const reply = screen.getByRole("listitem", { name: "Reply drafter" });
    expect(within(reply).getByText("Works now")).toBeInTheDocument();
    expect(within(reply).getByText(/It cannot send or change anything/)).toBeInTheDocument();
    expect(
      within(reply).getByRole("link", { name: "Use this agent: Reply drafter" }),
    ).toHaveAttribute("href", "/orgs/org-1/agents/new?starter=reply-drafter");
    const post = screen.getByRole("listitem", { name: "Announcement writer" });
    expect(within(post).getByText("Needs Slack")).toBeInTheDocument();
    expect(screen.getByRole("link", { name: "Start from a blank agent" })).toHaveAttribute(
      "href",
      "/orgs/org-1/agents/new?starter=blank",
    );
  });

  it("shows the choices for a starter that does not exist", () => {
    nav.search = new URLSearchParams("starter=nonsense");
    routeApi({});
    renderWithQuery(inOrg("developer", <AgentCreatePage />));
    expect(screen.getByRole("link", { name: "Start from a blank agent" })).toBeInTheDocument();
  });
});

const TOOLS = [CALCULATOR, HTTP_GET, SLACK_SEND];

describe("AgentCreatePage, from a starter", () => {
  const created = { [`POST ${CREATE}`]: agent({ id: "new-agent" }) };
  const open = (starter: string, routes: Record<string, unknown>) => {
    nav.search = new URLSearchParams(`starter=${starter}`);
    routeApi({ "GET /tools": TOOLS, ...NO_AI_CONNECTIONS, ...created, ...routes });
    renderWithQuery(inOrg("developer", <AgentCreatePage />));
    return userEvent.setup();
  };
  const ownKey = (models: unknown[], ...others: Integration[]) => ({
    [AI_STATUS]: OWN_KEY,
    [INTEGRATIONS]: pageOf([aiConnection(), ...others]),
    [MODELS]: { models },
  });

  it("asks two things, picks the account and model, and opens the agent ready to try", async () => {
    const user = open("price-helper", ownKey([choice("gemini-b"), choice("gemini-a", true)]));
    expect(screen.getByLabelText("Name")).toHaveValue("Price and VAT helper");
    expect(await screen.findByText(/Our Gemini/)).toHaveTextContent("gemini-a");
    await user.type(screen.getByLabelText(/Which rates should it use/), "VAT is 16%.");
    await user.click(screen.getByRole("button", { name: "Create and try it" }));

    await waitFor(() =>
      expect(router.push).toHaveBeenCalledWith("/orgs/org-1/agents/new-agent?try=price-helper"),
    );
    const { name, config } = sent();
    expect(name).toBe("Price and VAT helper");
    expect(config).toMatchObject({ model: "gemini-a", connection_id: "ai-1" });
    expect(config.system_instructions).toContain("VAT is 16%.");
    expect(config.tools).toEqual([
      { tool_key: "utility.calculate", requires_approval: true, max_attempts: 1, config: {} },
    ]);
  });

  it("works with this server's key and without the second answer, when that is optional", async () => {
    const user = open("reply-drafter", {});
    await screen.findByText(/This server's Gemini key/);
    await user.click(screen.getByRole("button", { name: "Create and try it" }));
    await waitFor(() => expect(callsTo("POST", CREATE)).toHaveLength(1));
    expect(sent().config.connection_id).toBeNull();
    expect(sent().config.tools).toEqual([]);
  });

  it("lets the person change the account and the model", async () => {
    const user = open("reply-drafter", ownKey([choice("gemini-a", true), choice("gemini-b")]));
    await user.click(await screen.findByRole("button", { name: "Change" }));
    const box = screen.getByLabelText("Model");
    await user.clear(box);
    await user.type(box, "gemini-b");
    await user.click(screen.getByRole("button", { name: "Create and try it" }));
    await waitFor(() => expect(callsTo("POST", CREATE)).toHaveLength(1));
    expect(sent().config.model).toBe("gemini-b");
  });

  it("asks for a model when none is recommended, instead of guessing", async () => {
    const user = open("reply-drafter", ownKey([choice("some-model")]));
    expect(await screen.findByLabelText("Model")).toHaveValue("");
    await user.click(screen.getByRole("button", { name: "Create and try it" }));
    expect(screen.getByText("Enter a model name.")).toBeInTheDocument();
    expect(callsTo("POST", CREATE)).toHaveLength(0);
  });

  it("asks which account when there are several", async () => {
    open("reply-drafter", {
      [AI_STATUS]: OWN_KEY,
      [INTEGRATIONS]: pageOf([aiConnection(), aiConnection({ id: "ai-2", name: "Second" })]),
    });
    expect(await screen.findByLabelText("AI provider")).toHaveValue("");
  });

  it("cannot create an agent that nothing can run, and says where to connect", async () => {
    open("reply-drafter", { [AI_STATUS]: NOTHING_CONNECTED });
    const link = await screen.findByRole("link", { name: "Connections page" });
    expect(link).toHaveAttribute("href", "/orgs/org-1/integrations?starter=reply-drafter");
    expect(screen.getByRole("button", { name: "Create and try it" })).toBeDisabled();
  });

  it("sends the person to connect Slack when the starter needs it, and back", async () => {
    open("announcement", {});
    const link = await screen.findByRole("link", { name: "Connections page" });
    expect(link).toHaveAttribute("href", "/orgs/org-1/integrations?starter=announcement");
    expect(screen.getByRole("button", { name: "Create and try it" })).toBeDisabled();
  });

  it("uses the only Slack channel there is, and always asks before posting", async () => {
    const user = open("announcement", ownKey([choice("gemini-a", true)], slack()));
    await screen.findByText(/C0123456789/);
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Create and try it" })).toBeEnabled(),
    );
    await user.click(screen.getByRole("button", { name: "Create and try it" }));
    await waitFor(() => expect(callsTo("POST", CREATE)).toHaveLength(1));
    expect(sent().config.system_instructions).toContain("C0123456789");
    expect(sent().config.tools).toEqual([
      {
        tool_key: SLACK_SEND.key,
        requires_approval: true,
        max_attempts: 1,
        config: { integration_id: "slack-1" },
      },
    ]);
  });

  it("asks which channel when several are allowed", async () => {
    const two = slack({ config: { allowed_channels: ["C0123456789", "C0999999999"] } });
    const user = open("announcement", ownKey([choice("gemini-a", true)], two));
    const channel = await screen.findByLabelText("Slack channel");
    await user.click(screen.getByRole("button", { name: "Create and try it" }));
    expect(screen.getByText("Choose a channel.")).toBeInTheDocument();
    await user.selectOptions(channel, "C0999999999");
    await user.click(screen.getByRole("button", { name: "Create and try it" }));
    await waitFor(() => expect(callsTo("POST", CREATE)).toHaveLength(1));
    expect(sent().config.system_instructions).toContain("C0999999999");
    expect(sent().config.system_instructions).not.toContain("C0123456789");
  });

  it("needs the second answer where the agent is useless without it", async () => {
    const http = aiConnection({ id: "http-1", provider: "http", name: "Site", config: {} });
    const user = open("website-check", ownKey([choice("gemini-a", true)], slack(), http));
    await waitFor(() =>
      expect(screen.getByRole("button", { name: "Create and try it" })).toBeEnabled(),
    );
    await user.click(screen.getByRole("button", { name: "Create and try it" }));
    expect(screen.getByText("The agent needs this to do its job.")).toBeInTheDocument();
    expect(callsTo("POST", CREATE)).toHaveLength(0);
  });

  it("shows why creating was refused and keeps what was typed", async () => {
    const user = open("reply-drafter", {
      [`POST ${CREATE}`]: apiError(409, "agent_name_taken", "An agent with that name exists."),
    });
    await screen.findByText(/This server's Gemini key/);
    await user.type(screen.getByLabelText(/about your business/), "We sell baskets.");
    await user.click(screen.getByRole("button", { name: "Create and try it" }));
    expect(await screen.findByText("An agent with that name exists.")).toBeInTheDocument();
    expect(screen.getByLabelText(/about your business/)).toHaveValue("We sell baskets.");
    expect(router.push).not.toHaveBeenCalled();
  });
});
