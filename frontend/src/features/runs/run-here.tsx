"use client";

import { useState } from "react";
import Link from "next/link";

import { ErrorNotice } from "@/components/error-notice";
import { Card, CardContent, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { ActionPreview } from "@/features/approvals/action-preview";
import { DecisionPanel } from "@/features/approvals/decision-panel";
import { RunOutcome } from "@/features/runs/run-outcome";
import { RunStatusBadge } from "@/features/runs/run-status-badge";
import { SwitchModel, canSwitchModel } from "@/features/runs/switch-model";
import { useApproval } from "@/lib/api/queries";
import type { OrgRole, RunDetail } from "@/lib/api/types";
import { canDecideApprovals } from "@/lib/permissions";

/** One run on its agent's page: the approval it waits for, or its answer. It updates by itself. */
export function RunHere({ orgId, run, role }: { orgId: string; run: RunDetail; role: OrgRole }) {
  // A decided request is no longer pending, but if handing the run on failed it must stay in view.
  const [approvalId, setApprovalId] = useState<string | null>(null);
  const pending = run.pending_approval?.id ?? null;
  if (pending && pending !== approvalId) setApprovalId(pending);
  const waiting = run.status === "awaiting_approval";

  return (
    <Card>
      <CardHeader>
        <div className="flex flex-wrap items-center gap-3">
          <CardTitle>{waiting ? "The agent stopped to ask you" : "Result"}</CardTitle>
          <RunStatusBadge status={run.status} />
        </div>
      </CardHeader>
      <CardContent className="space-y-4">
        {waiting && approvalId ? (
          <Asking key={approvalId} orgId={orgId} approvalId={approvalId} role={role} />
        ) : (
          <RunOutcome run={run} />
        )}
        {canSwitchModel(run, role) && <SwitchModel orgId={orgId} run={run} />}
        <p className="text-sm">
          <Link href={`/orgs/${orgId}/runs/${run.id}`} className="text-accent hover:underline">
            See every step
          </Link>
        </p>
      </CardContent>
    </Card>
  );
}

type AskingProps = { orgId: string; approvalId: string; role: OrgRole };

function Asking({ orgId, approvalId, role }: AskingProps) {
  const approval = useApproval(orgId, approvalId);
  if (!approval.data) {
    return approval.error ? (
      <ErrorNotice error={approval.error} />
    ) : (
      <Spinner label="Loading the request" />
    );
  }
  const data = approval.data;
  return (
    <>
      <p className="text-sm">
        It wants to use <strong className="font-medium">{data.tool_name ?? data.tool_key}</strong>{" "}
        with exactly this:
      </p>
      <ActionPreview toolKey={data.tool_key} input={data.proposed_input} />
      <DecisionPanel orgId={orgId} approval={data} mayDecide={canDecideApprovals(role)} />
    </>
  );
}
