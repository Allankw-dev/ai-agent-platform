"use client";

import { useState } from "react";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { useAgentVersions, usePublishVersion, useRollbackDeployment } from "@/lib/api/queries";
import type { Deployment } from "@/lib/api/types";

type Props = { orgId: string; deployment: Deployment; releaseCount: number };

/** Move the deployment to another version of its agent, or back to the previous release. */
export function PublishCard({ orgId, deployment, releaseCount }: Props) {
  const versions = useAgentVersions(orgId, deployment.agent_id, 100);
  const publish = usePublishVersion(orgId, deployment.id);
  const rollback = useRollbackDeployment(orgId, deployment.id);
  const [versionId, setVersionId] = useState("");
  const [note, setNote] = useState("");
  const [problem, setProblem] = useState<string | null>(null);
  const [confirmingRollback, setConfirmingRollback] = useState(false);

  const others = (versions.data?.items ?? []).filter((v) => v.id !== deployment.version_id);

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (!versionId) return setProblem("Choose the version to publish.");
    setProblem(null);
    publish.mutate(
      { version_id: versionId, ...(note.trim() ? { note: note.trim() } : {}) },
      {
        onSuccess: () => {
          setVersionId("");
          setNote("");
        },
      },
    );
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>Release</CardTitle>
        <CardDescription>
          Publishing changes what this deployment runs from now on. Runs already started keep their
          version.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <form onSubmit={submit} noValidate className="space-y-3">
          <div className="space-y-1.5">
            <label htmlFor="publish-version" className="text-sm font-medium">
              Version to publish
            </label>
            <Select
              id="publish-version"
              className="w-full"
              value={versionId}
              onChange={(event) => setVersionId(event.target.value)}
            >
              <option value="">Choose a version…</option>
              {others.map((version) => (
                <option key={version.id} value={version.id}>
                  Version {version.version}
                  {version.change_note ? `: ${version.change_note}` : ""}
                </option>
              ))}
            </Select>
          </div>
          <div className="space-y-1.5">
            <label htmlFor="publish-note" className="text-sm font-medium">
              Release note (optional)
            </label>
            <Input
              id="publish-note"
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
          <ErrorNotice error={versions.error ?? publish.error} />
          <Button type="submit" disabled={publish.isPending}>
            {publish.isPending ? "Publishing…" : "Publish version"}
          </Button>
        </form>

        {releaseCount > 1 && (
          <div className="space-y-2 border-t border-border pt-4">
            <ErrorNotice error={rollback.error} />
            {!confirmingRollback ? (
              <Button type="button" variant="outline" onClick={() => setConfirmingRollback(true)}>
                Roll back to the previous release
              </Button>
            ) : (
              <div className="space-y-2">
                <p className="text-sm">
                  Go back to the release before this one? This adds a new release; nothing is
                  deleted.
                </p>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    disabled={rollback.isPending}
                    onClick={() =>
                      rollback.mutate({}, { onSuccess: () => setConfirmingRollback(false) })
                    }
                  >
                    {rollback.isPending ? "Rolling back…" : "Confirm roll back"}
                  </Button>
                  <Button
                    type="button"
                    variant="ghost"
                    onClick={() => setConfirmingRollback(false)}
                  >
                    Cancel
                  </Button>
                </div>
              </div>
            )}
          </div>
        )}
      </CardContent>
    </Card>
  );
}
