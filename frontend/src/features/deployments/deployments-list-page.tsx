"use client";

import { useState } from "react";
import Link from "next/link";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { Spinner } from "@/components/ui/spinner";
import { CreateDeploymentForm } from "@/features/deployments/create-deployment-form";
import { DeploymentStatusBadge } from "@/features/deployments/deployment-status-badge";
import { useCurrentOrg } from "@/features/orgs/org-context";
import { useDeployments } from "@/lib/api/queries";
import type { DeploymentStatus } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { canManageDeployments } from "@/lib/permissions";

const PAGE_SIZE = 20;
const STATUS_OPTIONS: { value: DeploymentStatus | ""; label: string }[] = [
  { value: "", label: "All statuses" },
  { value: "active", label: "Active" },
  { value: "paused", label: "Paused" },
  { value: "retired", label: "Retired" },
];

export function DeploymentsListPage() {
  const org = useCurrentOrg();
  const mayManage = canManageDeployments(org.role);
  const [status, setStatus] = useState<DeploymentStatus | "">("");
  const [limit, setLimit] = useState(PAGE_SIZE);
  const [creating, setCreating] = useState(false);
  const deployments = useDeployments(org.id, { status: status || undefined, limit });

  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h2 className="text-lg font-semibold">Deployments</h2>
          <p className="text-sm text-muted-foreground">
            A deployment runs one fixed version of an agent under a stable name, so editing the
            agent never changes it until you publish.
          </p>
        </div>
        {mayManage && !creating && (
          <Button type="button" onClick={() => setCreating(true)}>
            Publish an agent
          </Button>
        )}
      </div>

      {creating && <CreateDeploymentForm orgId={org.id} onClose={() => setCreating(false)} />}

      <div className="flex items-center gap-2">
        <label htmlFor="deployment-status" className="sr-only">
          Status
        </label>
        <Select
          id="deployment-status"
          value={status}
          onChange={(event) => {
            setStatus(event.target.value as DeploymentStatus | "");
            setLimit(PAGE_SIZE);
          }}
        >
          {STATUS_OPTIONS.map((option) => (
            <option key={option.value} value={option.value}>
              {option.label}
            </option>
          ))}
        </Select>
        {deployments.data && (
          <span className="text-sm text-muted-foreground">
            {deployments.data.total} {deployments.data.total === 1 ? "deployment" : "deployments"}
          </span>
        )}
      </div>

      <ErrorNotice error={deployments.error} />
      {deployments.isPending && !deployments.error && <Spinner label="Loading deployments" />}
      {deployments.data && deployments.data.items.length === 0 && (
        <Card>
          <CardHeader>
            <CardTitle>{status ? "No deployments match" : "Nothing is deployed yet"}</CardTitle>
            <CardDescription>
              {status
                ? "Try another status."
                : mayManage
                  ? "Publish an agent to give it a stable name and a pinned version."
                  : "Owners, admins and developers can publish agents."}
            </CardDescription>
          </CardHeader>
        </Card>
      )}
      {deployments.data && deployments.data.items.length > 0 && (
        <Card>
          <CardContent className="p-0">
            <ul className="divide-y divide-border">
              {deployments.data.items.map((deployment) => (
                <li key={deployment.id}>
                  <Link
                    href={`/orgs/${org.id}/deployments/${deployment.id}`}
                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 hover:bg-muted/40"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <p className="text-sm font-medium">{deployment.name}</p>
                      <p className="text-xs text-muted-foreground">
                        <span className="font-mono">{deployment.slug}</span> ·{" "}
                        {deployment.agent_name} · version {deployment.version} · released{" "}
                        {formatDateTime(deployment.released_at)}
                      </p>
                    </div>
                    <DeploymentStatusBadge status={deployment.status} />
                  </Link>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      {deployments.data && deployments.data.total > deployments.data.items.length && (
        <Button variant="outline" size="sm" onClick={() => setLimit((value) => value + PAGE_SIZE)}>
          Show more
        </Button>
      )}
    </div>
  );
}
