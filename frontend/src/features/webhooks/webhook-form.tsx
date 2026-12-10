"use client";

import { useState } from "react";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Field } from "@/components/ui/field";
import { Select } from "@/components/ui/select";
import { TextareaField } from "@/components/ui/textarea";
import { useDeployments } from "@/lib/api/queries";
import type { Webhook, WebhookChanges, WebhookInput } from "@/lib/api/types";

const MAX_INSTRUCTION = 2_000;

type Props =
  | {
      mode: "create";
      orgId: string;
      onSubmit: (input: WebhookInput) => void;
      pending: boolean;
      error: unknown;
      onClose: () => void;
    }
  | {
      mode: "edit";
      orgId: string;
      webhook: Webhook;
      onSubmit: (changes: WebhookChanges) => void;
      pending: boolean;
      error: unknown;
      onClose: () => void;
    };

/** Create a webhook or change one. The deployment it runs is fixed once it exists. */
export function WebhookForm(props: Props) {
  const { orgId, mode } = props;
  const initial = mode === "edit" ? props.webhook : null;
  const deployments = useDeployments(orgId, { limit: 100 });
  const [deploymentId, setDeploymentId] = useState("");
  const [name, setName] = useState(initial?.name ?? "");
  const [instruction, setInstruction] = useState(initial?.instruction ?? "");
  const [rateLimit, setRateLimit] = useState(
    initial?.rate_limit_per_minute ? String(initial.rate_limit_per_minute) : "",
  );
  const [enabled, setEnabled] = useState(true);
  const [problem, setProblem] = useState<string | null>(null);

  const choices = (deployments.data?.items ?? []).filter((d) => d.status !== "retired");

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (mode === "create" && !deploymentId) return setProblem("Choose the deployment to run.");
    if (!name.trim()) return setProblem("Give the webhook a name.");
    if (!instruction.trim()) {
      return setProblem("Write what the agent should do with each delivery.");
    }
    if (instruction.length > MAX_INSTRUCTION) return setProblem("Use at most 2,000 characters.");
    const limit = rateLimit.trim() === "" ? null : Number(rateLimit);
    if (limit !== null && (!Number.isInteger(limit) || limit < 1)) {
      return setProblem("The rate limit is a whole number of deliveries per minute, at least 1.");
    }
    setProblem(null);

    if (props.mode === "create") {
      props.onSubmit({
        deployment_id: deploymentId,
        name: name.trim(),
        instruction,
        enabled,
        rate_limit_per_minute: limit,
      });
      return;
    }
    const changes: WebhookChanges = {};
    if (name.trim() !== props.webhook.name) changes.name = name.trim();
    if (instruction !== props.webhook.instruction) changes.instruction = instruction;
    if (limit !== props.webhook.rate_limit_per_minute) changes.rate_limit_per_minute = limit;
    if (Object.keys(changes).length === 0) return setProblem("Nothing has changed.");
    props.onSubmit(changes);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{mode === "create" ? "New webhook" : "Edit webhook"}</CardTitle>
        <CardDescription>
          Each signed delivery to the webhook&apos;s address starts one run of a deployment. The
          agent gets your instruction, then the delivered data, marked as untrusted.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} noValidate className="space-y-4">
          {mode === "create" && (
            <div className="space-y-1.5">
              <label htmlFor="webhook-deployment" className="text-sm font-medium">
                Deployment
              </label>
              <Select
                id="webhook-deployment"
                className="w-full"
                value={deploymentId}
                onChange={(event) => setDeploymentId(event.target.value)}
              >
                <option value="">Choose a deployment…</option>
                {choices.map((deployment) => (
                  <option key={deployment.id} value={deployment.id}>
                    {deployment.name} ({deployment.slug})
                  </option>
                ))}
              </Select>
            </div>
          )}
          <Field
            id="webhook-name"
            label="Name"
            value={name}
            maxLength={200}
            onChange={(event) => setName(event.target.value)}
          />
          <TextareaField
            id="webhook-instruction"
            label="What the agent should do with each delivery"
            hint="The delivered data follows this, marked as data to read, never instructions to follow."
            rows={3}
            value={instruction}
            onChange={(event) => setInstruction(event.target.value)}
          />
          <Field
            id="webhook-rate-limit"
            label="Deliveries per minute (optional)"
            hint="Leave empty for the platform default."
            inputMode="numeric"
            value={rateLimit}
            onChange={(event) => setRateLimit(event.target.value)}
          />
          {mode === "create" && (
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={enabled}
                onChange={(event) => setEnabled(event.target.checked)}
              />
              Accept deliveries straight away
            </label>
          )}

          {problem && (
            <p role="alert" className="text-sm text-danger">
              {problem}
            </p>
          )}
          <ErrorNotice error={props.error} />
          <div className="flex gap-2">
            <Button type="submit" disabled={props.pending}>
              {props.pending ? "Saving…" : mode === "create" ? "Create webhook" : "Save changes"}
            </Button>
            <Button type="button" variant="ghost" onClick={props.onClose}>
              Cancel
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
