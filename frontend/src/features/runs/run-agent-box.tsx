"use client";

import { useRef, useState } from "react";
import Link from "next/link";
import { useRouter, useSearchParams } from "next/navigation";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { TextareaField } from "@/components/ui/textarea";
import { starterById } from "@/features/agents/starters";
import { useCurrentOrg } from "@/features/orgs/org-context";
import { RunHere } from "@/features/runs/run-here";
import { isActiveRun, useRun, useStartRun } from "@/lib/api/queries";
import type { AgentStatus } from "@/lib/api/types";
import { newIdempotencyKey } from "@/lib/format";
import { canRunAgents } from "@/lib/permissions";

const MAX_MESSAGE = 20_000;

type Props = { agentId: string; status: AgentStatus; version: number | null };

/** Trying an agent on its own page: a message, then the approval and the answer below it. */
export function RunAgentBox(props: Props) {
  const org = useCurrentOrg();
  const { status } = props;

  if (!canRunAgents(org.role)) {
    return (
      <p className="text-sm text-muted-foreground">
        Only owners, admins and developers can run agents. You can open any run to see what
        happened.
      </p>
    );
  }
  if (status !== "draft" && status !== "active") {
    return (
      <p className="text-sm text-muted-foreground">This agent is {status}. Enable it to run it.</p>
    );
  }

  return <TryIt {...props} />;
}

function TryIt({ agentId, version }: Props) {
  const org = useCurrentOrg();
  const router = useRouter();
  const params = useSearchParams();
  const start = useStartRun(org.id, agentId);
  const [message, setMessage] = useState(() => starterById(params.get("try"))?.example ?? "");
  const [problem, setProblem] = useState<string | null>(null);
  const [started, setStarted] = useState<string | null>(null);
  // One key per message: a double click returns the same run instead of starting two.
  const key = useRef(newIdempotencyKey());

  const latest = useRun(org.id, started ?? params.get("run"));
  // The address can be edited by hand, so another agent's run is not shown here.
  const run = latest.data?.agent_id === agentId ? latest.data : undefined;
  const busy = isActiveRun(run?.status);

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
          setStarted(run.id);
          // So that reloading the page, or coming back to it, shows this run again.
          router.replace(`/orgs/${org.id}/agents/${agentId}?run=${run.id}`, { scroll: false });
        },
      },
    );
  }

  return (
    <div className="space-y-4">
      <Card>
        <CardHeader>
          <CardTitle>Try it</CardTitle>
          <CardDescription>
            Give it a task. It runs with the current version
            {version ? ` (version ${version})` : ""}, and the answer appears below.
          </CardDescription>
        </CardHeader>
        <CardContent className="grid gap-6 md:grid-cols-[3fr_2fr]">
          <form onSubmit={submit} noValidate className="space-y-3">
            <TextareaField
              id="run-message"
              label="Message"
              rows={4}
              value={message}
              error={problem}
              onChange={(event) => {
                setMessage(event.target.value);
                key.current = newIdempotencyKey();
              }}
            />
            <ErrorNotice error={start.error} />
            <Button type="submit" disabled={start.isPending || busy}>
              {start.isPending ? "Starting…" : "Run agent"}
            </Button>
            {busy && (
              <p className="text-xs text-muted-foreground">
                You can send another message when this run has finished.
              </p>
            )}
          </form>
          <dl className="space-y-4 text-sm">
            <div className="space-y-1">
              <dt className="font-medium">Instructions: its permanent job</dt>
              <dd className="text-muted-foreground">
                What it knows and how it works, every time.{" "}
                <Link
                  href={`/orgs/${org.id}/agents/${agentId}/edit`}
                  className="text-accent underline underline-offset-2"
                >
                  Edit instructions
                </Link>
              </dd>
            </div>
            <div className="space-y-1">
              <dt className="font-medium">Message: one task</dt>
              <dd className="text-muted-foreground">
                The question or work for this one time. Put today&apos;s question here, not in the
                instructions.
              </dd>
            </div>
          </dl>
        </CardContent>
      </Card>
      {run && <RunHere key={run.id} orgId={org.id} run={run} role={org.role} />}
      {started && !run && <ErrorNotice error={latest.error} />}
    </div>
  );
}
