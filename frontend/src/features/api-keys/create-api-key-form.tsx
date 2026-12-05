"use client";

import { useState } from "react";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { useCreateApiKey, useDeployments } from "@/lib/api/queries";
import type { ApiKeyCreated, ApiKeyScope } from "@/lib/api/types";

const SCOPES: { value: ApiKeyScope; label: string; hint: string }[] = [
  { value: "runs:create", label: "Start runs", hint: "runs:create" },
  { value: "runs:read", label: "Read runs and their events", hint: "runs:read" },
];

type Props = { orgId: string; onClose: () => void; onCreated: (key: ApiKeyCreated) => void };

/** A new API key: what it may do, which deployments it may call, and when it stops working. */
export function CreateApiKeyForm({ orgId, onClose, onCreated }: Props) {
  const create = useCreateApiKey(orgId);
  const deployments = useDeployments(orgId, { limit: 100 });
  const [name, setName] = useState("");
  const [scopes, setScopes] = useState<ApiKeyScope[]>(["runs:create", "runs:read"]);
  const [restricted, setRestricted] = useState(false);
  const [chosen, setChosen] = useState<string[]>([]);
  const [expires, setExpires] = useState("");
  const [rate, setRate] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  const callable = (deployments.data?.items ?? []).filter((d) => d.status !== "retired");
  const toggle = <T,>(list: T[], item: T) =>
    list.includes(item) ? list.filter((x) => x !== item) : [...list, item];

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!name.trim()) return setProblem("Give the key a name.");
    if (scopes.length === 0) return setProblem("Choose at least one thing the key may do.");
    if (restricted && chosen.length === 0)
      return setProblem("Choose the deployments this key may call, or allow every deployment.");
    let expiresAt: string | undefined;
    if (expires) {
      const end = new Date(`${expires}T23:59:59`);
      if (Number.isNaN(end.getTime()) || end.getTime() <= Date.now())
        return setProblem("The expiry date must be in the future.");
      expiresAt = end.toISOString();
    }
    let limit: number | undefined;
    if (rate) {
      limit = Number(rate);
      if (!Number.isInteger(limit) || limit < 1)
        return setProblem("The request limit must be a whole number, at least 1.");
    }
    setProblem(null);
    create.mutate(
      {
        name: name.trim(),
        scopes,
        ...(restricted ? { deployment_ids: chosen } : {}),
        ...(expiresAt ? { expires_at: expiresAt } : {}),
        ...(limit ? { rate_limit_per_minute: limit } : {}),
      },
      { onSuccess: onCreated },
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Create an API key</CardTitle>
        <CardDescription>
          A program uses the key to start and follow runs of your deployments. You will see the key
          once, right after creating it.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} noValidate className="space-y-5">
          <div className="space-y-1.5">
            <label htmlFor="key-name" className="text-sm font-medium">
              Name
            </label>
            <Input
              id="key-name"
              value={name}
              maxLength={100}
              onChange={(event) => setName(event.target.value)}
            />
          </div>

          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">The key may</legend>
            {SCOPES.map((scope) => (
              <label key={scope.value} className="flex items-center gap-2 text-sm">
                <input
                  type="checkbox"
                  checked={scopes.includes(scope.value)}
                  onChange={() => setScopes(toggle(scopes, scope.value))}
                />
                {scope.label}
                <span className="font-mono text-xs text-muted-foreground">{scope.hint}</span>
              </label>
            ))}
          </fieldset>

          <fieldset className="space-y-2">
            <legend className="text-sm font-medium">Deployments</legend>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="radio"
                name="reach"
                checked={!restricted}
                onChange={() => setRestricted(false)}
              />
              Every deployment, including ones published later
            </label>
            <label className="flex items-center gap-2 text-sm">
              <input
                type="radio"
                name="reach"
                checked={restricted}
                onChange={() => setRestricted(true)}
              />
              Only these deployments
            </label>
            {restricted && (
              <div className="ml-6 space-y-1.5">
                {callable.length === 0 && (
                  <p className="text-sm text-muted-foreground">There is nothing to choose yet.</p>
                )}
                {callable.map((deployment) => (
                  <label key={deployment.id} className="flex items-center gap-2 text-sm">
                    <input
                      type="checkbox"
                      checked={chosen.includes(deployment.id)}
                      onChange={() => setChosen(toggle(chosen, deployment.id))}
                    />
                    {deployment.name}
                    <span className="font-mono text-xs text-muted-foreground">
                      {deployment.slug}
                    </span>
                  </label>
                ))}
              </div>
            )}
          </fieldset>

          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="key-expires" className="text-sm font-medium">
                Expires (optional)
              </label>
              <Input
                id="key-expires"
                type="date"
                value={expires}
                onChange={(event) => setExpires(event.target.value)}
              />
              <p className="text-xs text-muted-foreground">Stops working at the end of that day.</p>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="key-rate" className="text-sm font-medium">
                Requests per minute (optional)
              </label>
              <Input
                id="key-rate"
                inputMode="numeric"
                value={rate}
                onChange={(event) => setRate(event.target.value)}
              />
              <p className="text-xs text-muted-foreground">
                The platform default applies if empty.
              </p>
            </div>
          </div>

          {problem && (
            <p role="alert" className="text-sm text-danger">
              {problem}
            </p>
          )}
          <ErrorNotice error={create.error} />
          <div className="flex gap-2">
            <Button type="submit" disabled={create.isPending}>
              {create.isPending ? "Creating…" : "Create key"}
            </Button>
            <Button type="button" variant="ghost" onClick={onClose}>
              Cancel
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
