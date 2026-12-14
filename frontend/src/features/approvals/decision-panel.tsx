"use client";

import { useState } from "react";

import { ErrorNotice } from "@/components/error-notice";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { TextareaField } from "@/components/ui/textarea";
import { summarizeAction } from "@/features/approvals/approval-format";
import { SlideToApprove } from "@/features/approvals/slide-to-approve";
import { ApiError } from "@/lib/api-client";
import { useDecideApproval } from "@/lib/api/queries";
import type { Approval } from "@/lib/api/types";
import { cn } from "@/lib/utils";

const MAX_NOTE = 500;

type Decision = "approve" | "reject";
type Props = {
  orgId: string;
  approval: Approval;
  mayDecide: boolean;
  /** On a phone, keep the buttons at the bottom of the screen. Only where this is the page. */
  pinned?: boolean;
};

const PINNED =
  "max-sm:fixed max-sm:inset-x-0 max-sm:bottom-0 max-sm:z-10 max-sm:border-t max-sm:border-border max-sm:bg-background max-sm:p-4 max-sm:pb-[max(1rem,env(safe-area-inset-bottom))] max-sm:[&_button]:h-11 max-sm:[&_button]:flex-1";

/** Approving or rejecting one request, by the same rules wherever it is shown. */
export function DecisionPanel({ orgId, approval: data, mayDecide, pinned = false }: Props) {
  const decide = useDecideApproval(orgId, data.id);
  const [note, setNote] = useState("");
  const [confirming, setConfirming] = useState(false);
  const [last, setLast] = useState<Decision | null>(null);
  const waiting = data.status === "pending";

  function submit(decision: Decision) {
    setLast(decision);
    decide.mutate(
      { decision, note: note.trim() || undefined },
      {
        onSuccess: () => {
          setNote("");
          setConfirming(false);
        },
      },
    );
  }

  // The decision was saved but the run could not be handed to a worker (the queue was down):
  // pressing the same button again hands it over, so offer exactly that.
  const handOverFailed =
    decide.error instanceof ApiError && decide.error.code === "queue_unavailable" && last !== null;

  return (
    <>
      {/* Outside the decision box on purpose: when a click is refused because someone else
          decided first, the box disappears as the page refreshes, and the reason must not. */}
      <ErrorNotice error={handOverFailed ? null : decide.error} />

      {waiting && mayDecide && (
        <Card>
          <CardHeader>
            <CardTitle className="text-base">Your decision</CardTitle>
            <CardDescription>
              Approving lets the run continue and carries out the action once. Rejecting tells the
              agent a person said no. A note is shown to the agent.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <TextareaField
              id="decision-note"
              label="Note (optional)"
              value={note}
              maxLength={MAX_NOTE}
              hint={`${note.length} of ${MAX_NOTE} characters`}
              onChange={(event) => setNote(event.target.value)}
            />
            {data.needs_other_approver && (
              <Alert variant="info">
                You started this run, and this organization requires a different person to approve
                its actions. Ask another owner or admin, or reject it yourself.
              </Alert>
            )}
            {confirming && !data.needs_other_approver ? (
              <div className={cn("space-y-3", pinned && PINNED)}>
                <p className="text-sm font-medium">Approve and run this action now?</p>
                <div className="flex flex-wrap gap-2">
                  <Button disabled={decide.isPending} onClick={() => submit("approve")}>
                    {decide.isPending ? "Approving…" : "Yes, approve and run it"}
                  </Button>
                  <Button
                    variant="ghost"
                    disabled={decide.isPending}
                    onClick={() => setConfirming(false)}
                  >
                    Back
                  </Button>
                </div>
              </div>
            ) : (
              <div className={cn("flex flex-wrap gap-2", pinned && PINNED)}>
                {!data.needs_other_approver && (
                  <>
                    {pinned && (
                      <div className="w-full space-y-3 sm:hidden">
                        {/* The slide is the whole confirmation, so what it does is always in sight. */}
                        <p
                          aria-hidden="true"
                          data-testid="slide-action"
                          className="line-clamp-2 break-words text-sm"
                        >
                          {summarizeAction(data.tool_key, data.proposed_input)}
                        </p>
                        <SlideToApprove
                          disabled={decide.isPending}
                          onApprove={() => submit("approve")}
                        />
                      </div>
                    )}
                    <Button
                      disabled={decide.isPending}
                      onClick={() => setConfirming(true)}
                      // On a phone the slide is what is seen; this stays for screen readers and keyboards.
                      className={cn(pinned && "max-sm:sr-only max-sm:focus-visible:not-sr-only")}
                    >
                      Approve
                    </Button>
                  </>
                )}
                <Button
                  variant="outline"
                  disabled={decide.isPending}
                  onClick={() => submit("reject")}
                >
                  {decide.isPending && last === "reject" ? "Rejecting…" : "Reject"}
                </Button>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {waiting && !mayDecide && (
        <Alert variant="info">
          Only owners and admins can approve or reject. Ask one of them to decide.
        </Alert>
      )}

      {handOverFailed && (
        <Alert variant="error">
          <div className="space-y-2">
            <p>
              {decide.error instanceof ApiError
                ? decide.error.message
                : "The run could not continue."}
            </p>
            <Button size="sm" disabled={decide.isPending} onClick={() => last && submit(last)}>
              Try again
            </Button>
          </div>
        </Alert>
      )}
    </>
  );
}
