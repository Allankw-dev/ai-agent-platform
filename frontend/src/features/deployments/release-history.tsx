"use client";

import { useState } from "react";

import { ErrorNotice } from "@/components/error-notice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { useReleases } from "@/lib/api/queries";
import { formatDateTime } from "@/lib/format";

const PAGE_SIZE = 20;

/** Every publishing of a version to this deployment, newest first. Never rewritten. */
export function ReleaseHistory({ orgId, deploymentId }: { orgId: string; deploymentId: string }) {
  const [limit, setLimit] = useState(PAGE_SIZE);
  const releases = useReleases(orgId, deploymentId, limit);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Release history</CardTitle>
        <CardDescription>
          A rollback is a new release of an earlier version, so nothing here is ever changed or
          removed.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <ErrorNotice error={releases.error} />
        {releases.isPending && !releases.error && <Spinner label="Loading releases" />}
        {releases.data && (
          <ul className="divide-y divide-border rounded-lg border border-border">
            {releases.data.items.map((release) => (
              <li key={release.id} className="space-y-0.5 px-4 py-3">
                <p className="text-sm font-medium">
                  Release {release.sequence}: version {release.agent_version}
                  {release.is_current && (
                    <Badge variant="success" className="ml-2">
                      Current
                    </Badge>
                  )}
                </p>
                <p className="text-xs text-muted-foreground">
                  {release.action === "rollback" ? "Rolled back" : "Published"}
                  {release.released_by_name ? ` by ${release.released_by_name}` : ""} ·{" "}
                  {formatDateTime(release.released_at)}
                </p>
                {release.note && <p className="text-sm">{release.note}</p>}
              </li>
            ))}
          </ul>
        )}
        {releases.data && releases.data.total > releases.data.items.length && (
          <Button
            variant="outline"
            size="sm"
            onClick={() => setLimit((value) => value + PAGE_SIZE)}
          >
            Show more
          </Button>
        )}
      </CardContent>
    </Card>
  );
}
