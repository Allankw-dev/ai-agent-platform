import type {
  AgentConfigInput,
  AgentRead,
  Integration,
  IntegrationProvider,
  LLMProvider,
  MemoryConfig,
  ModelChoice,
  ToolAssignmentInput,
} from "@/lib/api/types";
import { isAiProvider, llmProviderOf } from "@/features/integrations/integration-form-model";

/**
 * The agent form's state and rules, kept free of React so they can be tested on their own.
 * Validation mirrors the API's rules to give quick feedback; the API remains the source of truth.
 */

/**
 * Finished Gemini models, for when no connection can say what its key offers: this server's own key,
 * or a list that failed to load. Keep in step with RECOMMENDED in the API's model_catalog.py.
 */
export const MODEL_SUGGESTIONS: ModelChoice[] = [
  { id: "gemini-3.5-flash-lite", name: "Gemini 3.5 Flash-Lite" },
  { id: "gemini-3.6-flash", name: "Gemini 3.6 Flash" },
  { id: "gemini-3.8-flash", name: "Gemini 3.8 Flash" },
].map((model) => ({ ...model, recommended: true, preview: false }));

export const DEFAULT_MODEL = MODEL_SUGGESTIONS[0].id;

/** The platform's default ceilings (the API enforces the real ones and explains any refusal). */
export const LIMITS = {
  maxIterations: { min: 1, max: 25 },
  maxToolCalls: { min: 1, max: 100 },
  timeoutSeconds: { min: 5, max: 300 },
  maxTotalTokens: { min: 1_000, max: 500_000 },
  costBudgetUsd: { max: 5 },
  maxOutputTokens: { min: 1, max: 65_536 },
} as const;

const DEFAULT_MEMORY: MemoryConfig = { conversation_memory: false, max_history_messages: 20 };
const MODEL_PATTERN = /^[A-Za-z0-9][A-Za-z0-9._:/-]{0,99}$/;

export type ToolSelection = {
  toolKey: string;
  requiresApproval: boolean;
  /** How often one call may be attempted. Ignored while the tool needs approval. */
  maxAttempts: number;
  /**
   * The tool's settings. For a tool that needs an integration this is `{ integration_id }`, chosen
   * in the form; for other tools it is carried through untouched.
   */
  config: Record<string, unknown>;
  /** The integration type the tool needs (undefined or null when it needs none). */
  provider?: IntegrationProvider | null;
};

/**
 * A tool that needs an integration and has none chosen gets the only fitting one (active and of
 * the right type), if there is exactly one. With none or several, the person chooses.
 */
export function autoChooseIntegrations(
  tools: ToolSelection[],
  integrations: { id: string; provider: IntegrationProvider; status: string }[] | undefined,
): ToolSelection[] {
  if (!integrations) return tools;
  let changed = false;
  const next = tools.map((selection) => {
    if (!selection.provider || integrationIdOf(selection)) return selection;
    const fitting = integrations.filter(
      (item) => item.provider === selection.provider && item.status === "active",
    );
    const only = fitting.length === 1 ? fitting[0] : undefined;
    if (!only) return selection;
    changed = true;
    return { ...selection, config: { ...selection.config, integration_id: only.id } };
  });
  return changed ? next : tools;
}

type Connection = Pick<Integration, "id" | "provider" | "status" | "has_credential">;

/** An AI connection that can be used right now: enabled, with a key. */
export const isUsableConnection = (item: Connection) =>
  isAiProvider(item.provider) && item.status === "active" && item.has_credential;

/**
 * Where nothing was chosen and this server shares no key, the only usable connection is chosen for
 * the person; with several, they must choose (""). With none the agent can still be prepared.
 * A choice somebody made is never replaced, not even one that was deleted.
 */
export function resolveConnection(
  chosen: string | null,
  integrations: Connection[] | undefined,
  platformKey: boolean | undefined,
): string | null {
  if (chosen !== null || !integrations || platformKey !== false) return chosen;
  const usable = integrations.filter(isUsableConnection);
  if (usable.length === 0) return null;
  return usable.length === 1 ? usable[0].id : "";
}

/** Which provider an agent with this connection runs on. This server's own key is for Gemini. */
export function providerOf(
  values: AgentFormValues,
  connectionId: string | null,
  integrations: Pick<Integration, "id" | "provider">[] | undefined,
): LLMProvider {
  if (connectionId === null) return "gemini";
  const chosen = integrations?.find((item) => item.id === connectionId);
  return chosen && isAiProvider(chosen.provider) ? llmProviderOf(chosen.provider) : values.provider;
}

/** The models to offer: what the connection's key can use, or suggestions where nobody can say. */
export function offeredModels(
  provider: LLMProvider,
  connectionId: string | null,
  listed: ModelChoice[] | undefined,
  problem: unknown,
): ModelChoice[] {
  if (provider === "gemini" && (!connectionId || problem)) return MODEL_SUGGESTIONS;
  return listed ?? [];
}

/**
 * The model to show. Until somebody chooses one for this provider, it is the first recommended model
 * that is really offered, or none: a model of another provider does not fit.
 */
export function modelFor(
  values: AgentFormValues,
  provider: LLMProvider,
  offered: ModelChoice[],
  chosen: boolean,
): string {
  if (chosen && provider === values.provider) return values.model;
  return offered.find((model) => model.recommended)?.id ?? "";
}

/** The integration chosen for a tool, or "" when none is chosen yet. */
export function integrationIdOf(selection: ToolSelection): string {
  const id = selection.config.integration_id;
  return typeof id === "string" ? id : "";
}

export type AgentFormValues = {
  name: string;
  description: string;
  /** The provider that `model` was typed for. */
  provider: LLMProvider;
  model: string;
  /** The AI connection to use. null: this server's key. "": a choice is needed. */
  connectionId: string | null;
  instructions: string;
  objectives: string;
  tools: ToolSelection[];
  maxIterations: string;
  maxToolCalls: string;
  timeoutSeconds: string;
  maxTotalTokens: string;
  costBudget: string;
  maxOutputTokens: string;
  /** Carried through untouched: conversation memory is not applied to runs yet. */
  memory: MemoryConfig;
  changeNote: string;
};

export type AgentFormField =
  | "name"
  | "description"
  | "model"
  | "connectionId"
  | "instructions"
  | "objectives"
  | "maxIterations"
  | "maxToolCalls"
  | "timeoutSeconds"
  | "maxTotalTokens"
  | "costBudget"
  | "maxOutputTokens"
  | "tools"
  | "changeNote";

export type AgentFormErrors = Partial<Record<AgentFormField, string>>;

export function emptyFormValues(): AgentFormValues {
  return {
    name: "",
    description: "",
    provider: "gemini",
    model: DEFAULT_MODEL,
    connectionId: null,
    instructions: "",
    objectives: "",
    tools: [],
    maxIterations: "10",
    maxToolCalls: "20",
    timeoutSeconds: "120",
    maxTotalTokens: "50000",
    costBudget: "",
    maxOutputTokens: "",
    memory: { ...DEFAULT_MEMORY },
    changeNote: "",
  };
}

/** Form values for editing: the agent's details plus its current version's settings. */
export function valuesFromAgent(agent: AgentRead): AgentFormValues {
  const base = emptyFormValues();
  const version = agent.current_version;
  const values: AgentFormValues = {
    ...base,
    name: agent.name,
    description: agent.description ?? "",
  };
  if (!version) return values;
  const limits = version.limits;
  return {
    ...values,
    provider: version.provider,
    model: version.model,
    // A deleted connection leaves no id. It must not quietly turn into this server's key.
    connectionId: version.uses_connection ? (version.connection_id ?? "") : null,
    instructions: version.system_instructions,
    objectives: version.objectives ?? "",
    tools: version.tools.map((tool) => ({
      toolKey: tool.tool_key,
      requiresApproval: tool.requires_approval,
      maxAttempts: tool.max_attempts,
      config: tool.config,
      provider: tool.provider,
    })),
    maxIterations: String(limits.max_iterations ?? base.maxIterations),
    maxToolCalls: String(limits.max_tool_calls ?? base.maxToolCalls),
    timeoutSeconds: String(limits.timeout_seconds ?? base.timeoutSeconds),
    maxTotalTokens: String(limits.max_total_tokens ?? base.maxTotalTokens),
    costBudget: limits.cost_budget_usd == null ? "" : String(limits.cost_budget_usd),
    maxOutputTokens:
      version.model_params.max_output_tokens == null
        ? ""
        : String(version.model_params.max_output_tokens),
    memory: {
      conversation_memory: version.memory_config.conversation_memory ?? false,
      max_history_messages: version.memory_config.max_history_messages ?? 20,
    },
  };
}

const WHOLE_NUMBER = /^\d+$/;
const DECIMAL = /^\d+(\.\d+)?$/;

function checkWholeNumber(
  value: string,
  range: { min: number; max: number },
  label: string,
): string | undefined {
  const text = value.trim();
  if (!WHOLE_NUMBER.test(text)) return `Enter a whole number for ${label}.`;
  const number = Number(text);
  if (number < range.min || number > range.max) {
    return `Use a number from ${range.min.toLocaleString("en")} to ${range.max.toLocaleString("en")}.`;
  }
  return undefined;
}

export function validateAgentForm(
  values: AgentFormValues,
  mode: "create" | "edit",
): AgentFormErrors {
  const errors: AgentFormErrors = {};

  const name = values.name.trim();
  if (name.length < 2) errors.name = "Use at least 2 characters.";
  else if (name.length > 200) errors.name = "Use at most 200 characters.";

  if (values.description.trim().length > 2_000) {
    errors.description = "Use at most 2,000 characters.";
  }

  const model = values.model.trim();
  if (!model) errors.model = "Enter a model name.";
  else if (!MODEL_PATTERN.test(model)) {
    errors.model = "Use letters, numbers and . _ : / - only, starting with a letter or number.";
  }

  if (values.connectionId === "") errors.connectionId = "Choose an AI provider.";

  if (!values.instructions.trim()) errors.instructions = "Tell the agent what it should do.";
  else if (values.instructions.length > 20_000)
    errors.instructions = "Use at most 20,000 characters.";

  if (values.objectives.trim().length > 4_000) errors.objectives = "Use at most 4,000 characters.";

  const iterations = checkWholeNumber(values.maxIterations, LIMITS.maxIterations, "model calls");
  if (iterations) errors.maxIterations = iterations;
  const toolCalls = checkWholeNumber(values.maxToolCalls, LIMITS.maxToolCalls, "tool calls");
  if (toolCalls) errors.maxToolCalls = toolCalls;
  const timeout = checkWholeNumber(values.timeoutSeconds, LIMITS.timeoutSeconds, "seconds");
  if (timeout) errors.timeoutSeconds = timeout;
  const tokens = checkWholeNumber(values.maxTotalTokens, LIMITS.maxTotalTokens, "tokens");
  if (tokens) errors.maxTotalTokens = tokens;

  const budget = values.costBudget.trim();
  if (budget) {
    if (!DECIMAL.test(budget) || Number(budget) <= 0) {
      errors.costBudget = "Enter an amount in US dollars greater than 0, or leave it empty.";
    } else if (Number(budget) > LIMITS.costBudgetUsd.max) {
      errors.costBudget = `The platform allows at most $${LIMITS.costBudgetUsd.max} per run.`;
    }
  }

  if (values.maxOutputTokens.trim()) {
    const output = checkWholeNumber(values.maxOutputTokens, LIMITS.maxOutputTokens, "tokens");
    if (output) errors.maxOutputTokens = output;
  }

  if (values.tools.some((tool) => tool.provider && !integrationIdOf(tool))) {
    errors.tools = "Choose an integration for each tool that needs one.";
  }

  if (mode === "edit" && values.changeNote.trim().length > 500) {
    errors.changeNote = "Use at most 500 characters.";
  }
  return errors;
}

/** The API's shape for these values. Call only after validation passes. */
export function toAgentConfig(values: AgentFormValues): AgentConfigInput {
  const budget = values.costBudget.trim();
  const output = values.maxOutputTokens.trim();
  const tools: ToolAssignmentInput[] = values.tools.map((tool) => ({
    tool_key: tool.toolKey,
    requires_approval: tool.requiresApproval,
    // An action a person approves runs at most once; the API refuses anything else.
    max_attempts: tool.requiresApproval ? 1 : tool.maxAttempts,
    config: tool.config,
  }));
  return {
    provider: values.provider,
    connection_id: values.connectionId || null,
    model: values.model.trim(),
    system_instructions: values.instructions,
    objectives: values.objectives.trim() ? values.objectives : null,
    model_params: { max_output_tokens: output ? Number(output) : null },
    memory_config: values.memory,
    limits: {
      max_iterations: Number(values.maxIterations.trim()),
      max_tool_calls: Number(values.maxToolCalls.trim()),
      timeout_seconds: Number(values.timeoutSeconds.trim()),
      max_total_tokens: Number(values.maxTotalTokens.trim()),
      cost_budget_usd: budget ? Number(budget) : null,
    },
    tools,
  };
}

/** Do two configurations behave identically? Tool order does not matter. */
export function sameConfig(a: AgentConfigInput, b: AgentConfigInput): boolean {
  const normalize = (config: AgentConfigInput) =>
    JSON.stringify({
      ...config,
      tools: [...config.tools].sort((x, y) => x.tool_key.localeCompare(y.tool_key)),
    });
  return normalize(a) === normalize(b);
}
