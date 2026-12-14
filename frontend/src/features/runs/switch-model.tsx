"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { offeredModels, toAgentConfig, valuesFromAgent } from "@/features/agents/agent-form-model";
import { ConfirmRepeat } from "@/features/runs/confirm-repeat";
import { useAgent, useConnectionModels, useCreateVersion, useStartRun } from "@/lib/api/queries";
import type { AgentRead, OrgRole, RunDetail } from "@/lib/api/types";
import { newIdempotencyKey } from "@/lib/format";
import { canManageAgents, canRunAgents } from "@/lib/permissions";

/** A deployment's runs keep the version it pins, so there is no model to switch there. */
export const canSwitchModel = (run: RunDetail, role: OrgRole) =>
  run.error_code === "model_overloaded" &&
  run.deployment_id === null &&
  Boolean(run.input.message) &&
  canRunAgents(role) &&
  canManageAgents(role);

/**
 * After a run failed because its model was overloaded: save the agent with another model, as a new
 * version, and run the same message. Nothing changes until the button is pressed.
 */
export function SwitchModel({ orgId, run }: { orgId: string; run: RunDetail }) {
  const agent = useAgent(orgId, run.agent_id);
  // What the failed run used. Saving a version changes the agent, so this is remembered.
  const [failed, setFailed] = useState<AgentRead | null>(null);
  if (agent.data && !failed) setFailed(agent.data);

  if (!failed?.current_version) return <ErrorNotice error={agent.error} />;
  if (failed.current_version.id !== run.agent_version_id) {
    return (
      <p className="text-sm text-muted-foreground">
        The agent has changed since this run: it is now version {failed.current_version.version},
        with the model {failed.current_version.model}. “Run again” uses that version.
      </p>
    );
  }
  return <Switcher orgId={orgId} run={run} agent={failed} />;
}

function Switcher({ orgId, run, agent }: { orgId: string; run: RunDetail; agent: AgentRead }) {
  const router = useRouter();
  const values = valuesFromAgent(agent);
  const models = useConnectionModels(orgId, values.connectionId);
  const createVersion = useCreateVersion(orgId, agent.id);
  const start = useStartRun(orgId, agent.id);
  const [chosen, setChosen] = useState<string | null>(null);
  const [saved, setSaved] = useState<string | null>(null);
  const [confirming, setConfirming] = useState(false);

  const options = offeredModels(
    values.provider,
    values.connectionId,
    models.data?.models,
    models.error,
  ).filter((model) => model.id !== values.model);
  const model = chosen ?? options[0]?.id ?? "";
  const pending = createVersion.isPending || start.isPending;

  async function switchAndRun() {
    try {
      // If only starting the run failed the last time, the version is already there.
      if (saved !== model) {
        await createVersion.mutateAsync({
          config: toAgentConfig({ ...values, model }),
          change_note: `Switched from ${values.model}, which was overloaded`,
        });
        setSaved(model);
      }
      const next = await start.mutateAsync({
        message: run.input.message ?? "",
        idempotencyKey: newIdempotencyKey(),
      });
      router.push(`/orgs/${orgId}/runs/${next.id}`);
    } catch {
      setConfirming(false); // the mutation holds the reason, which is shown below
    }
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Try another model</CardTitle>
        <CardDescription>
          Your key and your agent are fine. This saves the agent as a new version with the model you
          choose, and sends the same message again.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        {options.length > 0 ? (
          <div className="max-w-md space-y-1.5">
            <label htmlFor="switch-model" className="text-sm font-medium">
              Use this model instead
            </label>
            <Select
              id="switch-model"
              className="w-full"
              value={model}
              disabled={pending}
              onChange={(event) => setChosen(event.target.value)}
            >
              {options.map((option) => (
                <option key={option.id} value={option.id}>
                  {option.id}
                  {option.recommended ? " (recommended)" : option.preview ? " (preview)" : ""}
                </option>
              ))}
            </Select>
          </div>
        ) : (
          <p className="text-sm text-muted-foreground">
            {models.isLoading
              ? "Loading the models your key can use…"
              : "No other model could be listed. You can type one in the agent's settings."}
          </p>
        )}
        <ErrorNotice error={createVersion.error ?? start.error} />
        {confirming ? (
          <ConfirmRepeat
            action="Switch and run anyway"
            pending={pending}
            onConfirm={switchAndRun}
            onCancel={() => setConfirming(false)}
          />
        ) : (
          <Button
            disabled={pending || !model}
            onClick={() => (run.may_have_acted ? setConfirming(true) : void switchAndRun())}
          >
            {pending ? "Starting…" : "Switch model and run again"}
          </Button>
        )}
      </CardContent>
    </Card>
  );
}
