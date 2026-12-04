"use client";

import { useRef, useState } from "react";
import { useRouter } from "next/navigation";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { TextareaField } from "@/components/ui/textarea";
import { useRunDeployment } from "@/lib/api/queries";
import type { DeploymentStatus, OrgRole } from "@/lib/api/types";
import { newIdempotencyKey } from "@/lib/format";
import { canRunAgents } from "@/lib/permissions";

const MAX_MESSAGE = 20_000;

type Props = {
  orgId: string;
  role: OrgRole;
  deploymentId: string;
  status: DeploymentStatus;
  version: number;
};

/** Start a run through the deployment, with the version it is pinned to. */
export function RunDeploymentBox({ orgId, role, deploymentId, status, version }: Props) {
  const router = useRouter();
  const start = useRunDeployment(orgId, deploymentId);
  const [message, setMessage] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const key = useRef(newIdempotencyKey());

  if (!canRunAgents(role)) {
    return (
      <p className="text-sm text-muted-foreground">
        Only owners, admins and developers can start runs.
      </p>
    );
  }
  if (status !== "active") {
    return (
      <p className="text-sm text-muted-foreground">
        This deployment is {status}.{" "}
        {status === "paused" ? "Resume it to start runs." : "It cannot run again."}
      </p>
    );
  }

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!message.trim()) return setProblem("Write a message for the agent.");
    if (message.length > MAX_MESSAGE) return setProblem("Use at most 20,000 characters.");
    setProblem(null);
    start.mutate(
      { message, idempotencyKey: key.current },
      {
        onSuccess: (run) => {
          key.current = newIdempotencyKey();
          router.push(`/orgs/${orgId}/runs/${run.id}`);
        },
      },
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Run this deployment</CardTitle>
        <CardDescription>
          It runs version {version}, whatever the agent&apos;s current version is.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} noValidate className="space-y-3">
          <TextareaField
            id="deployment-run-message"
            label="Message"
            rows={3}
            value={message}
            error={problem}
            onChange={(event) => {
              setMessage(event.target.value);
              key.current = newIdempotencyKey();
            }}
          />
          <ErrorNotice error={start.error} />
          <Button type="submit" disabled={start.isPending}>
            {start.isPending ? "Starting…" : "Run"}
          </Button>
        </form>
      </CardContent>
    </Card>
  );
}
