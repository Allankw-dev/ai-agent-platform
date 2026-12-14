"use client";

import Link from "next/link";

import { ErrorNotice } from "@/components/error-notice";
import { Select } from "@/components/ui/select";
import {
  integrationIdOf,
  isUsableConnection,
  type ToolSelection,
} from "@/features/agents/agent-form-model";
import { PROVIDER_LABELS, describeSettings } from "@/features/integrations/integration-form-model";
import type { Integration, ToolInfo } from "@/lib/api/types";

export type IntegrationList = {
  items: Integration[] | undefined;
  loading: boolean;
  error: unknown;
};

/** Which integration a tool should use. Only active integrations of the right type are offered. */
export function IntegrationChoice({
  tool,
  choice,
  integrationsHref,
  integrations,
  onPick,
}: {
  tool: ToolInfo;
  choice: ToolSelection;
  /** Where to connect one. It can name the page to come back to. */
  integrationsHref: string;
  integrations: IntegrationList;
  onPick: (integrationId: string) => void;
}) {
  const label = tool.provider ? PROVIDER_LABELS[tool.provider] : "";
  const options = (integrations.items ?? []).filter(
    (item) => item.provider === tool.provider && item.status === "active",
  );
  const current = integrationIdOf(choice);
  const chosen = options.find((item) => item.id === current);
  const gone = current !== "" && !chosen && !integrations.loading && !integrations.error;

  if (integrations.loading) {
    return <p className="text-sm text-muted-foreground">Loading integrations…</p>;
  }
  if (integrations.error) return <ErrorNotice error={integrations.error} />;
  if (options.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        {gone
          ? `The ${label} integration chosen earlier is disabled or deleted. `
          : `No active ${label} integration yet. `}
        Add one in the{" "}
        <Link href={integrationsHref} className="text-accent underline">
          Integrations tab
        </Link>
        , then come back and choose it here.
      </p>
    );
  }
  return (
    <div className="space-y-1.5">
      <label htmlFor={`tool-${tool.key}-integration`} className="text-sm font-medium">
        Integration for {tool.name}
      </label>
      <Select
        id={`tool-${tool.key}-integration`}
        className="w-full"
        value={chosen ? current : ""}
        onChange={(event) => onPick(event.target.value)}
      >
        <option value="">Choose an integration…</option>
        {options.map((item) => (
          <option key={item.id} value={item.id}>
            {item.name}
          </option>
        ))}
      </Select>
      {chosen && <p className="text-xs text-muted-foreground">{describeSettings(chosen)}</p>}
      {gone && (
        <p className="text-xs text-danger">
          The integration chosen earlier is disabled or deleted. Choose another.
        </p>
      )}
    </div>
  );
}

const PLATFORM = "platform";

/** Whose AI account the agent runs on: this server's, where it is shared, or a connected one. */
export function ConnectionChoice({
  integrationsHref,
  connections,
  error,
  platformKey,
  chosen,
  deleted,
  problem,
  onPick,
}: {
  /** Where to connect one. It can name the page to come back to. */
  integrationsHref: string;
  connections: Integration[] | undefined;
  error: unknown;
  platformKey: boolean | undefined;
  /** null: this server's key. "": a choice is needed. */
  chosen: string | null;
  /** The saved version's connection was deleted, and none has been chosen since. */
  deleted: boolean;
  problem?: string;
  onPick: (connectionId: string | null) => void;
}) {
  if (error) return <ErrorNotice error={error} />;
  if (!connections || platformKey === undefined) {
    return <p className="text-sm text-muted-foreground">Loading AI providers…</p>;
  }
  const usable = connections.filter(isUsableConnection);
  const unusable = Boolean(chosen) && !usable.some((item) => item.id === chosen);
  const value =
    chosen === null ? (platformKey ? PLATFORM : "") : unusable || chosen === "" ? "" : chosen;

  if (!platformKey && usable.length === 0) {
    return (
      <p className="text-sm text-muted-foreground">
        {unusable && "The AI connection chosen earlier cannot be used right now. "}
        {deleted && "The AI connection this agent used was deleted. "}
        Connect an AI provider to run agents. An owner or admin can do this in the{" "}
        <Link href={integrationsHref} className="text-accent underline">
          Integrations tab
        </Link>
        .
      </p>
    );
  }
  return (
    <div className="space-y-1.5">
      <label htmlFor="agent-connection" className="text-sm font-medium">
        AI provider
      </label>
      <Select
        id="agent-connection"
        className="w-full"
        value={value}
        aria-invalid={problem ? true : undefined}
        onChange={(event) => onPick(event.target.value === PLATFORM ? null : event.target.value)}
      >
        {value === "" && <option value="">Choose an AI provider…</option>}
        {platformKey && <option value={PLATFORM}>This server&apos;s Gemini key</option>}
        {usable.map((item) => (
          <option key={item.id} value={item.id}>
            {item.name} ({PROVIDER_LABELS[item.provider]})
          </option>
        ))}
      </Select>
      {deleted && (
        <p className="text-xs text-danger">
          The AI connection this agent used was deleted. Choose another.
        </p>
      )}
      {unusable && (
        <p className="text-xs text-danger">
          The AI connection chosen earlier cannot be used right now: it is disabled, deleted or has
          no key. Choose another, or ask an admin.
        </p>
      )}
      {problem && (
        <p role="alert" className="text-xs text-danger">
          {problem}
        </p>
      )}
    </div>
  );
}
