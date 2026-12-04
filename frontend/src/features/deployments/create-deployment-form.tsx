"use client";

import { useState } from "react";
import { useRouter } from "next/navigation";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useAgents, useCreateDeployment } from "@/lib/api/queries";

const SLUG = /^[a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?$/;

type Props = { orgId: string; onClose: () => void };

/** Publish an agent's current version under a stable name. */
export function CreateDeploymentForm({ orgId, onClose }: Props) {
  const router = useRouter();
  const agents = useAgents(orgId, { limit: 100 });
  const create = useCreateDeployment(orgId);
  const [agentId, setAgentId] = useState("");
  const [name, setName] = useState("");
  const [slug, setSlug] = useState("");
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState<string | null>(null);

  // Only agents that can run and have a version to publish.
  const publishable = (agents.data?.items ?? []).filter(
    (agent) =>
      agent.current_version !== null && (agent.status === "draft" || agent.status === "active"),
  );
  const chosen = publishable.find((agent) => agent.id === agentId);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!chosen) return setProblem("Choose the agent to publish.");
    if (!name.trim()) return setProblem("Give the deployment a name.");
    if (slug && !SLUG.test(slug))
      return setProblem("Use lowercase letters, digits and hyphens for the slug.");
    setProblem(null);
    create.mutate(
      {
        agent_id: chosen.id,
        name: name.trim(),
        ...(slug ? { slug } : {}),
        ...(note.trim() ? { note: note.trim() } : {}),
      },
      { onSuccess: (deployment) => router.push(`/orgs/${orgId}/deployments/${deployment.id}`) },
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Publish an agent</CardTitle>
        <CardDescription>
          The deployment runs the agent&apos;s current version as it is now. Editing the agent later
          changes nothing here until you publish a new version.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} noValidate className="space-y-4">
          <div className="space-y-1.5">
            <label htmlFor="deployment-agent" className="text-sm font-medium">
              Agent
            </label>
            <Select
              id="deployment-agent"
              className="w-full"
              value={agentId}
              onChange={(event) => setAgentId(event.target.value)}
            >
              <option value="">Choose an agent…</option>
              {publishable.map((agent) => (
                <option key={agent.id} value={agent.id}>
                  {agent.name} (version {agent.current_version?.version})
                </option>
              ))}
            </Select>
          </div>
          <div className="space-y-1.5">
            <label htmlFor="deployment-name" className="text-sm font-medium">
              Name
            </label>
            <Input
              id="deployment-name"
              value={name}
              maxLength={200}
              onChange={(event) => setName(event.target.value)}
            />
          </div>
          <div className="space-y-1.5">
            <label htmlFor="deployment-slug" className="text-sm font-medium">
              Slug (optional)
            </label>
            <Input
              id="deployment-slug"
              value={slug}
              maxLength={63}
              onChange={(event) => setSlug(event.target.value)}
              aria-describedby="deployment-slug-hint"
            />
            <p id="deployment-slug-hint" className="text-xs text-muted-foreground">
              Lowercase letters, digits and hyphens. Made from the name if left empty, and it cannot
              be changed later.
            </p>
          </div>
          <div className="space-y-1.5">
            <label htmlFor="deployment-note" className="text-sm font-medium">
              Release note (optional)
            </label>
            <Input
              id="deployment-note"
              value={note}
              maxLength={500}
              onChange={(event) => setNote(event.target.value)}
            />
          </div>
          {problem && (
            <p role="alert" className="text-sm text-danger">
              {problem}
            </p>
          )}
          <ErrorNotice error={create.error} />
          <div className="flex gap-2">
            <Button type="submit" disabled={create.isPending}>
              {create.isPending ? "Publishing…" : "Publish"}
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
