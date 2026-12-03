"use client";

import { useState } from "react";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { useResumeRuns, useRunControl, useStopRuns } from "@/lib/api/queries";
import { formatDateTime } from "@/lib/format";

const DANGER = "border-danger/40 text-danger hover:bg-danger/10";

const runs = (count: number) => `${count} ${count === 1 ? "run was" : "runs were"}`;

/**
 * The emergency stop, for owners and admins. Stopping cancels every queued, running and waiting
 * run and refuses new ones; resuming only lets runs start again.
 *
 * Stopping is safe to repeat, so the button is offered even while the current state is still
 * loading or could not be loaded: when something is going wrong is the worst time to hide it.
 */
export function RunStopCard({ orgId }: { orgId: string }) {
  const control = useRunControl(orgId);
  const stop = useStopRuns(orgId);
  const resume = useResumeRuns(orgId);
  const [confirming, setConfirming] = useState(false);
  const [notice, setNotice] = useState<string | null>(null);

  if (control.data?.stopped) {
    const who = control.data.stopped_by_name ?? "An owner or admin";
    const when = control.data.stopped_at ? ` on ${formatDateTime(control.data.stopped_at)}` : "";
    return (
      <Card className="border-danger/40">
        <CardHeader>
          <CardTitle>Runs are stopped</CardTitle>
          <CardDescription>
            {who} stopped every run in this organization{when}. No new run can start until runs are
            resumed. Runs that were cancelled stay cancelled.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-3">
          {notice && (
            <p role="status" className="text-sm">
              {notice}
            </p>
          )}
          <ErrorNotice error={resume.error} />
          <Button
            type="button"
            disabled={resume.isPending}
            onClick={() => {
              setNotice(null);
              resume.mutate();
            }}
          >
            {resume.isPending ? "Resuming…" : "Resume runs"}
          </Button>
        </CardContent>
      </Card>
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Emergency stop</CardTitle>
        <CardDescription>
          Cancels every run that is queued, running or waiting for approval, and refuses new runs
          until you resume them. An action already in flight, such as a request that was already
          sent, cannot be recalled; nothing after it starts.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-3">
        <ErrorNotice error={stop.error} />
        {!confirming ? (
          <Button
            type="button"
            variant="outline"
            className={DANGER}
            onClick={() => {
              stop.reset();
              setConfirming(true);
            }}
          >
            Stop all runs
          </Button>
        ) : (
          <div className="space-y-3">
            <p className="text-sm">
              Stop every run in this organization now? Runs that are cancelled cannot be brought
              back, and nobody can start a run until an owner or admin resumes them.
            </p>
            <div className="flex gap-2">
              <Button
                type="button"
                variant="outline"
                className={DANGER}
                disabled={stop.isPending}
                onClick={() =>
                  stop.mutate(undefined, {
                    onSuccess: (result) => {
                      setConfirming(false);
                      setNotice(`Stopped. ${runs(result.cancelled_runs)} cancelled.`);
                    },
                  })
                }
              >
                {stop.isPending ? "Stopping…" : "Yes, stop all runs"}
              </Button>
              <Button type="button" variant="ghost" onClick={() => setConfirming(false)}>
                Keep runs going
              </Button>
            </div>
          </div>
        )}
      </CardContent>
    </Card>
  );
}
