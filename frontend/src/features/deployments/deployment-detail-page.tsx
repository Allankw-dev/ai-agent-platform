"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams } from "next/navigation";

import { ErrorNotice } from "@/components/error-notice";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { DeploymentStatusBadge } from "@/features/deployments/deployment-status-badge";
import { PublishCard } from "@/features/deployments/publish-card";
import { ReleaseHistory } from "@/features/deployments/release-history";
import { RunDeploymentBox } from "@/features/deployments/run-deployment-box";
import { useCurrentOrg } from "@/features/orgs/org-context";
import { ApiError } from "@/lib/api-client";
import { useChangeDeploymentState, useDeployment, useReleases } from "@/lib/api/queries";
import { formatDateTime } from "@/lib/format";
import { canManageDeployments } from "@/lib/permissions";

export function DeploymentDetailPage() {
  const org = useCurrentOrg();
  const { deploymentId } = useParams<{ deploymentId: string }>();
  const deployment = useDeployment(org.id, deploymentId);
  const releases = useReleases(org.id, deploymentId, 1);
  const change = useChangeDeploymentState(org.id, deploymentId);
  const [confirmingRetire, setConfirmingRetire] = useState(false);
  const mayManage = canManageDeployments(org.role);

  if (deployment.isPending && !deployment.error) return <Spinner label="Loading deployment" />;
  if (deployment.error instanceof ApiError && deployment.error.status === 404) {
    return (
      <Card className="max-w-lg">
        <CardHeader>
          <CardTitle>Deployment not found</CardTitle>
          <CardDescription>It may belong to another organization.</CardDescription>
          <div className="pt-4">
            <Link
              href={`/orgs/${org.id}/deployments`}
              className={buttonVariants({ variant: "outline" })}
            >
              Back to deployments
            </Link>
          </div>
        </CardHeader>
      </Card>
    );
  }
  if (deployment.error || !deployment.data) return <ErrorNotice error={deployment.error} />;
  const d = deployment.data;

  return (
    <div className="max-w-3xl space-y-6">
      <div className="space-y-2">
        <Link
          href={`/orgs/${org.id}/deployments`}
          className="text-sm text-muted-foreground hover:text-foreground"
        >
          ← Deployments
        </Link>
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-xl font-semibold">{d.name}</h2>
          <DeploymentStatusBadge status={d.status} />
        </div>
        <p className="text-sm text-muted-foreground">
          <span className="font-mono">{d.slug}</span> · agent{" "}
          <Link href={`/orgs/${org.id}/agents/${d.agent_id}`} className="underline">
            {d.agent_name}
          </Link>{" "}
          · runs version {d.version}, released {formatDateTime(d.released_at)}
        </p>
      </div>

      {d.status === "paused" && (
        <p role="status" className="text-sm text-muted-foreground">
          Paused: no new run can start through this deployment until it is resumed.
        </p>
      )}
      {d.status === "retired" && (
        <p role="status" className="text-sm text-muted-foreground">
          Retired: this deployment can no longer run or change. Its slug stays reserved.
        </p>
      )}

      {mayManage && d.status !== "retired" && (
        <Card>
          <CardHeader>
            <CardTitle>State</CardTitle>
            <CardDescription>
              Pausing stops new runs but keeps everything else, so you can fix and resume. Retiring
              is permanent.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-3">
            <ErrorNotice error={change.error} />
            <div className="flex flex-wrap gap-2">
              {d.status === "active" ? (
                <Button
                  type="button"
                  variant="outline"
                  disabled={change.isPending}
                  onClick={() => change.mutate("pause")}
                >
                  Pause
                </Button>
              ) : (
                <Button
                  type="button"
                  variant="outline"
                  disabled={change.isPending}
                  onClick={() => change.mutate("resume")}
                >
                  Resume
                </Button>
              )}
              {!confirmingRetire ? (
                <Button
                  type="button"
                  variant="outline"
                  className="border-danger/40 text-danger hover:bg-danger/10"
                  onClick={() => setConfirmingRetire(true)}
                >
                  Retire
                </Button>
              ) : (
                <>
                  <Button
                    type="button"
                    variant="outline"
                    className="border-danger/40 text-danger hover:bg-danger/10"
                    disabled={change.isPending}
                    onClick={() => change.mutate("retire")}
                  >
                    Yes, retire it
                  </Button>
                  <Button type="button" variant="ghost" onClick={() => setConfirmingRetire(false)}>
                    Keep it
                  </Button>
                </>
              )}
            </div>
            {confirmingRetire && (
              <p className="text-sm">
                Retire this deployment for good? It cannot run or be published again, and its slug
                cannot be reused.
              </p>
            )}
          </CardContent>
        </Card>
      )}

      <RunDeploymentBox
        orgId={org.id}
        role={org.role}
        deploymentId={d.id}
        status={d.status}
        version={d.version}
      />
      {mayManage && d.status !== "retired" && (
        <PublishCard orgId={org.id} deployment={d} releaseCount={releases.data?.total ?? 0} />
      )}
      <ReleaseHistory orgId={org.id} deploymentId={d.id} />
    </div>
  );
}
