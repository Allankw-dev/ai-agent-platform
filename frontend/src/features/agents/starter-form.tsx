"use client";

import { useState } from "react";
import Link from "next/link";

import { ErrorNotice } from "@/components/error-notice";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { Spinner } from "@/components/ui/spinner";
import { TextareaField } from "@/components/ui/textarea";
import { ConnectionChoice, IntegrationChoice } from "@/features/agents/agent-choices";
import {
  autoChooseIntegrations,
  integrationIdOf,
  validateAgentForm,
  type AgentFormValues,
  type ToolSelection,
} from "@/features/agents/agent-form-model";
import { ModelField } from "@/features/agents/model-field";
import { starterValues, type Starter } from "@/features/agents/starters";
import { useAgentAi } from "@/features/agents/use-agent-ai";
import { useIntegrations, useTools } from "@/lib/api/queries";
import type { Integration } from "@/lib/api/types";

type Errors = ReturnType<typeof validateAgentForm> & { facts?: string; channel?: string };

const channelsOf = (integration: Integration | undefined): string[] => {
  const channels = integration?.config.allowed_channels;
  return Array.isArray(channels) ? channels.filter((id) => typeof id === "string") : [];
};

type Props = {
  orgId: string;
  starter: Starter;
  submitting: boolean;
  error: unknown;
  onSubmit: (values: AgentFormValues) => void;
};

/**
 * Creating an agent from a starter: a name and one question. The AI account, model, integration and
 * channel are only asked about when there is more than one sensible answer.
 */
export function StarterForm({ orgId, starter, submitting, error, onSubmit }: Props) {
  const [name, setName] = useState(starter.name);
  const [facts, setFacts] = useState("");
  const [pickedChannel, setPickedChannel] = useState("");
  // What can differ from the starter: the account, the model and the integrations.
  const [choices, setChoices] = useState(() =>
    starterValues(starter, { name: starter.name, facts: "", channel: null }),
  );
  const [modelChosen, setModelChosen] = useState(false);
  const [changingAi, setChangingAi] = useState(false);
  const [errors, setErrors] = useState<Errors>({});

  const integrations = useIntegrations(orgId, 100);
  const catalog = useTools();
  const ai = useAgentAi(orgId, choices, modelChosen);
  const integrationsHref = `/orgs/${orgId}/integrations?starter=${starter.id}`;

  const tools = autoChooseIntegrations(choices.tools, integrations.data?.items);
  const integrationOf = (tool: ToolSelection) =>
    integrations.data?.items.find((item) => item.id === integrationIdOf(tool));
  const available = (tool: ToolSelection) =>
    !tool.provider ||
    integrations.data?.items.some(
      (item) => item.provider === tool.provider && item.status === "active",
    );

  const posts = tools.find((tool) => tool.provider === "slack");
  const slack = posts && integrationOf(posts);
  const channels = channelsOf(slack);
  const channel = channels.length === 1 ? channels[0] : pickedChannel;

  const canReachAi = ai.connectionId !== null || ai.platformKey === true;
  const askAi =
    !ai.loading && (changingAi || !canReachAi || ai.connectionId === "" || ai.model === "");
  const blocked =
    ai.loading ||
    !canReachAi ||
    !tools.every(available) ||
    (slack !== undefined && channels.length === 0);

  const pickIntegration = (toolKey: string, integrationId: string) =>
    setChoices((current) => ({
      ...current,
      tools: current.tools.map((tool) =>
        tool.toolKey === toolKey
          ? { ...tool, config: integrationId ? { integration_id: integrationId } : {} }
          : tool,
      ),
    }));

  function submit(event: React.FormEvent) {
    event.preventDefault();
    const values: AgentFormValues = {
      ...starterValues(starter, { name, facts, channel: posts ? channel : null }),
      provider: ai.provider,
      connectionId: ai.connectionId,
      model: ai.model,
      tools,
    };
    const found: Errors = validateAgentForm(values, "create");
    if (starter.question.required && !facts.trim()) {
      found.facts = "The agent needs this to do its job.";
    }
    if (slack && !channels.includes(channel)) found.channel = "Choose a channel.";
    setErrors(found);
    if (Object.keys(found).length === 0) onSubmit(values);
  }

  return (
    <form onSubmit={submit} noValidate className="max-w-2xl">
      <Card>
        <CardHeader>
          <CardTitle>{starter.name}</CardTitle>
          <CardDescription>{starter.description}</CardDescription>
        </CardHeader>
        <CardContent className="space-y-5">
          <ErrorNotice error={error} />
          <Field
            id="agent-name"
            label="Name"
            value={name}
            maxLength={200}
            onChange={(event) => setName(event.target.value)}
            error={errors.name}
          />
          <TextareaField
            id="starter-facts"
            label={`${starter.question.label}${starter.question.required ? "" : " (optional)"}`}
            value={facts}
            onChange={(event) => setFacts(event.target.value)}
            error={errors.facts ?? errors.instructions}
            hint={`${starter.question.hint} It remembers this every time.`}
            placeholder={starter.question.example}
            rows={4}
          />

          {tools.map((tool) => {
            const info = tool.provider && catalog.data?.find((entry) => entry.key === tool.toolKey);
            return info ? (
              <IntegrationChoice
                key={tool.toolKey}
                tool={info}
                choice={tool}
                integrationsHref={integrationsHref}
                integrations={{
                  items: integrations.data?.items,
                  loading: integrations.isPending && !integrations.error,
                  error: integrations.error,
                }}
                onPick={(integrationId) => pickIntegration(tool.toolKey, integrationId)}
              />
            ) : null;
          })}
          <ErrorNotice error={catalog.error} />
          {errors.tools && (
            <p role="alert" className="text-sm text-danger">
              {errors.tools}
            </p>
          )}
          {channels.length > 1 && (
            <div className="space-y-1.5">
              <label htmlFor="starter-channel" className="text-sm font-medium">
                Slack channel
              </label>
              <Select
                id="starter-channel"
                className="w-full"
                value={pickedChannel}
                aria-invalid={errors.channel ? true : undefined}
                onChange={(event) => setPickedChannel(event.target.value)}
              >
                <option value="">Choose a channel…</option>
                {channels.map((id) => (
                  <option key={id} value={id}>
                    {id}
                  </option>
                ))}
              </Select>
              {errors.channel && (
                <p role="alert" className="text-xs text-danger">
                  {errors.channel}
                </p>
              )}
            </div>
          )}

          {askAi || ai.error ? (
            <div className="grid gap-4 sm:grid-cols-2">
              <ConnectionChoice
                integrationsHref={integrationsHref}
                connections={ai.connections}
                error={ai.error}
                platformKey={ai.platformKey}
                chosen={ai.connectionId}
                deleted={false}
                problem={errors.connectionId}
                onPick={(connectionId) => setChoices((current) => ({ ...current, connectionId }))}
              />
              {canReachAi && ai.connectionId !== "" && (
                <ModelField
                  value={ai.model}
                  models={ai.offered}
                  loading={ai.loading}
                  problem={ai.modelsProblem}
                  error={errors.model}
                  onChange={(model) => {
                    setModelChosen(true);
                    setChangingAi(true);
                    setChoices((current) => ({ ...current, provider: ai.provider, model }));
                  }}
                />
              )}
            </div>
          ) : ai.loading ? (
            <Spinner label="Choosing a model" />
          ) : (
            <div className="flex flex-wrap items-center gap-3">
              <p className="text-sm text-muted-foreground">
                Thinks with {ai.connection?.name ?? "This server's Gemini key"}, model {ai.model}.
              </p>
              <Button type="button" variant="ghost" size="sm" onClick={() => setChangingAi(true)}>
                Change
              </Button>
            </div>
          )}

          <div className="flex flex-wrap items-center gap-3">
            <Button type="submit" disabled={submitting || blocked}>
              {submitting ? "Creating…" : "Create and try it"}
            </Button>
            <Link
              href={`/orgs/${orgId}/agents/new`}
              className={buttonVariants({ variant: "ghost" })}
            >
              Choose another
            </Link>
          </div>
        </CardContent>
      </Card>
    </form>
  );
}
