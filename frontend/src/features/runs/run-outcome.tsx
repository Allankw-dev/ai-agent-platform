import { Alert } from "@/components/ui/alert";
import { Spinner } from "@/components/ui/spinner";
import { isActiveRun } from "@/lib/api/queries";
import type { RunDetail } from "@/lib/api/types";
import { formatWait, secondsSince } from "@/lib/format";

/** The answer, why there is none, or what the run is waiting for. */
export function RunOutcome({ run }: { run: RunDetail }) {
  const text = run.output?.text?.trim();
  if (isActiveRun(run.status)) {
    return (
      <div className="space-y-2">
        <Spinner
          label={
            run.status === "queued"
              ? "Waiting for a worker to pick this up"
              : run.status === "awaiting_approval"
                ? "Waiting for a person to approve or reject an action"
                : "The agent is working"
          }
        />
        <p className="text-xs text-muted-foreground">This page updates by itself.</p>
        {run.status === "queued" && secondsSince(run.created_at) >= 60 && (
          <Alert variant="info">
            This run has been waiting for {formatWait(secondsSince(run.created_at))}. The background
            worker may be stopped or busy. It will start as soon as a worker is free, or you can
            cancel it and try again.
          </Alert>
        )}
      </div>
    );
  }
  return (
    <div className="space-y-3">
      {run.status === "failed" && <Alert variant="error">{run.error ?? "The run failed."}</Alert>}
      {run.status === "cancelled" && (
        <Alert variant="info">This run was cancelled before it finished.</Alert>
      )}
      {text ? (
        <div className="space-y-1">
          {run.status !== "succeeded" && (
            <p className="text-xs text-muted-foreground">The agent&apos;s last reply:</p>
          )}
          <p className="text-sm whitespace-pre-wrap">{text}</p>
        </div>
      ) : (
        run.status === "succeeded" && (
          <p className="text-sm text-muted-foreground">The agent returned no text.</p>
        )
      )}
    </div>
  );
}
