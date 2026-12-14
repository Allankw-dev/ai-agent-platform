import type { Integration, IntegrationProvider, LLMProvider } from "@/lib/api/types";

/** The services agents' tools can use. Others exist in the API for later phases. */
export const SERVICE_PROVIDERS = ["http", "slack"] as const;
/** AI providers an organization can connect with its own key. */
export const AI_PROVIDERS = [
  "gemini",
  "openrouter",
  "groq",
  "mistral",
  "deepseek",
  "custom_ai",
] as const;
export type AiProvider = (typeof AI_PROVIDERS)[number];
export type CreatableProvider = (typeof SERVICE_PROVIDERS)[number] | AiProvider;

export const isAiProvider = (provider: IntegrationProvider): provider is AiProvider =>
  (AI_PROVIDERS as readonly string[]).includes(provider);

/** What an agent's settings call the provider behind a connection. */
export const llmProviderOf = (provider: AiProvider): LLMProvider =>
  provider === "custom_ai" ? "custom" : provider;

/** Where to get a key for each AI provider. A service by address has its own place. */
export const KEY_PAGES: Record<AiProvider, { label: string; url: string } | null> = {
  gemini: { label: "Google AI Studio", url: "https://aistudio.google.com/apikey" },
  openrouter: { label: "OpenRouter", url: "https://openrouter.ai/settings/keys" },
  groq: { label: "Groq", url: "https://console.groq.com/keys" },
  mistral: { label: "Mistral", url: "https://console.mistral.ai/api-keys" },
  deepseek: { label: "DeepSeek", url: "https://platform.deepseek.com/api_keys" },
  custom_ai: null,
};

/** Providers we have seen complete a real run with a real key. The others are marked as new. */
const PROVEN: readonly AiProvider[] = ["gemini"];
export const isNewProvider = (provider: AiProvider) => !PROVEN.includes(provider);

export const PROVIDER_LABELS: Record<IntegrationProvider, string> = {
  http: "HTTP / API",
  slack: "Slack",
  github: "GitHub",
  gmail: "Gmail",
  google_calendar: "Google Calendar",
  webhook: "Webhook",
  gemini: "Google Gemini",
  openrouter: "OpenRouter",
  groq: "Groq",
  mistral: "Mistral",
  deepseek: "DeepSeek",
  custom_ai: "Another service",
};

export type IntegrationFormValues = {
  provider: CreatableProvider;
  name: string;
  /** One host name per line (HTTP). */
  hosts: string;
  authHeader: string;
  authScheme: string;
  /** One Slack channel id per line (Slack). */
  channels: string;
  /** Where an AI service of your own choice is reached. */
  baseUrl: string;
  /** The secret to save. Only used when adding an integration; never filled in from the server. */
  secret: string;
};

export const EMPTY_FORM: IntegrationFormValues = {
  provider: "http",
  name: "",
  hosts: "",
  authHeader: "Authorization",
  authScheme: "Bearer",
  channels: "",
  baseUrl: "",
  secret: "",
};

/** A new AI connection starts with its provider's name, so there is only a key to paste. */
export const EMPTY_AI_FORM: IntegrationFormValues = {
  ...EMPTY_FORM,
  provider: "gemini",
  name: PROVIDER_LABELS.gemini,
};

/** Lines (or comma- or space-separated items) typed into a textarea, trimmed, blanks dropped. */
export function splitItems(text: string): string[] {
  return text
    .split(/[\s,]+/)
    .map((item) => item.trim())
    .filter(Boolean);
}

/** The non-secret settings to send, for the chosen provider. The server validates them again. */
export function toConfig(values: IntegrationFormValues): Record<string, unknown> {
  if (values.provider === "custom_ai") return { base_url: values.baseUrl.trim() };
  if (isAiProvider(values.provider)) return {};
  if (values.provider === "slack") return { allowed_channels: splitItems(values.channels) };
  return {
    allowed_hosts: splitItems(values.hosts),
    auth_header: values.authHeader.trim() || "Authorization",
    auth_scheme: values.authScheme.trim(),
  };
}

function strings(value: unknown): string[] {
  return Array.isArray(value)
    ? value.filter((item): item is string => typeof item === "string")
    : [];
}

/** Form values for editing an existing integration. The secret is never loaded: it can't be. */
export function fromIntegration(integration: Integration): IntegrationFormValues {
  const config = integration.config;
  const provider: CreatableProvider =
    integration.provider === "slack" || isAiProvider(integration.provider)
      ? integration.provider
      : "http";
  return {
    ...EMPTY_FORM,
    provider,
    name: integration.name,
    hosts: strings(config.allowed_hosts).join("\n"),
    authHeader: typeof config.auth_header === "string" ? config.auth_header : "Authorization",
    authScheme: typeof config.auth_scheme === "string" ? config.auth_scheme : "Bearer",
    channels: strings(config.allowed_channels).join("\n"),
    baseUrl: typeof config.base_url === "string" ? config.base_url : "",
  };
}

/** A one-line description of what the integration allows, for the list. */
export function describeSettings(integration: Integration): string {
  if (isAiProvider(integration.provider)) {
    const address = integration.config.base_url;
    return [
      integration.has_credential
        ? "Agents that choose it run on your own account with this provider."
        : "Agents cannot use it until a key is saved.",
      ...(typeof address === "string" ? [`Address: ${address}`] : []),
    ].join(" ");
  }
  if (integration.provider === "slack") {
    const channels = strings(integration.config.allowed_channels);
    return channels.length
      ? `Allowed channels: ${channels.join(", ")}`
      : "No channels allowed yet, so agents cannot post anywhere.";
  }
  if (integration.provider === "http") {
    const hosts = strings(integration.config.allowed_hosts);
    return hosts.length
      ? `Allowed hosts: ${hosts.join(", ")}`
      : "No hosts allowed yet, so agents cannot call anything.";
  }
  return "Not available yet.";
}
