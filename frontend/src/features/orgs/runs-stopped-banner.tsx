"use client";

import Link from "next/link";
import { OctagonPause } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { useRunControl } from "@/lib/api/queries";
import type { OrgRole } from "@/lib/api/types";
import { canStopRuns } from "@/lib/permissions";

/**
 * Shown on every page of an organization while its runs are stopped, to everyone in it, so that
 * nobody is left wondering why runs are refused. Shows nothing while loading or if it fails.
 */
export function RunsStoppedBanner({ orgId, role }: { orgId: string; role: OrgRole }) {
  const control = useRunControl(orgId);
  if (!control.data?.stopped) return null;
  return (
    <Alert variant="error" className="flex items-start gap-2 rounded-xl py-2">
      <OctagonPause aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>
        <strong className="font-medium">Runs are stopped.</strong> No agent can start a run until an
        owner or admin resumes them
        {canStopRuns(role) ? (
          <>
            {" "}
            on the{" "}
            <Link href={`/orgs/${orgId}/usage`} className="underline underline-offset-2">
              Usage page
            </Link>
          </>
        ) : null}
        .
      </span>
    </Alert>
  );
}
