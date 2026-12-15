"use client";

import Link from "next/link";
import { PlugZap } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { useAiStatus } from "@/lib/api/queries";
import type { OrgRole } from "@/lib/api/types";
import { canManageIntegrations } from "@/lib/permissions";

/**
 * Shown on every page of an organization whose agents cannot reach any AI model yet. Shows nothing
 * while loading or if it fails.
 */
export function ConnectAiBanner({ orgId, role }: { orgId: string; role: OrgRole }) {
  const status = useAiStatus(orgId);
  if (!status.data || status.data.platform_key || status.data.connected) return null;
  return (
    <Alert variant="info" className="flex items-start gap-2 rounded-xl py-2">
      <PlugZap aria-hidden className="mt-0.5 size-4 shrink-0" />
      <span>
        <strong className="font-medium">Connect an AI provider to run agents.</strong>{" "}
        {canManageIntegrations(role) ? (
          <>
            Add your own key on the{" "}
            <Link href={`/orgs/${orgId}/integrations`} className="underline underline-offset-2">
              Connections page
            </Link>
            .
          </>
        ) : (
          "An owner or admin can do this."
        )}
      </span>
    </Alert>
  );
}
