"use client";

import Link from "next/link";
import { useParams, usePathname } from "next/navigation";

import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { ErrorNotice } from "@/components/error-notice";
import { ConnectAiBanner } from "@/features/orgs/connect-ai-banner";
import { OrgProvider } from "@/features/orgs/org-context";
import { OrgNav } from "@/features/orgs/org-nav";
import { QuickMenu } from "@/features/orgs/quick-menu";
import { RunsStoppedBanner } from "@/features/orgs/runs-stopped-banner";
import { ApiError } from "@/lib/api-client";
import { useOrganization, usePendingApprovalCount } from "@/lib/api/queries";
import { ROLE_LABELS, canViewApprovals } from "@/lib/permissions";

export function OrgShell({ children }: { children: React.ReactNode }) {
  const { orgId } = useParams<{ orgId: string }>();
  const pathname = usePathname();
  const { data: org, error, isPending } = useOrganization(orgId);
  // Only people who may see approvals ask how many are waiting.
  const pending = usePendingApprovalCount(orgId, org !== undefined && canViewApprovals(org.role));

  if (isPending && !error) return <Spinner label="Loading organization" />;

  if (error instanceof ApiError && error.status === 404) {
    return (
      <Card className="mx-auto max-w-lg text-center">
        <CardHeader>
          <CardTitle>Organization not found</CardTitle>
          <CardDescription>
            It may have been deleted, or you may not be a member of it.
          </CardDescription>
          <div className="pt-4">
            <Link href="/dashboard" className={buttonVariants({ variant: "outline" })}>
              Back to your organizations
            </Link>
          </div>
        </CardHeader>
      </Card>
    );
  }
  if (error || !org) return <ErrorNotice error={error} />;

  return (
    <OrgProvider value={org}>
      <div className="md:grid md:grid-cols-[16rem_minmax(0,1fr)]">
        <aside className="space-y-4 border-border px-5 pt-6 md:sticky md:top-16 md:h-[calc(100svh-4rem)] md:space-y-6 md:overflow-y-auto md:border-r md:px-3 md:py-6">
          <div className="flex items-start justify-between gap-3 md:block md:space-y-3 md:px-3">
            <div className="min-w-0 space-y-1.5">
              <h1 className="text-xl font-bold leading-tight md:text-lg">{org.name}</h1>
              <Badge variant={org.role === "owner" ? "default" : "muted"}>
                {ROLE_LABELS[org.role]}
              </Badge>
            </div>
            <QuickMenu orgId={org.id} role={org.role} />
          </div>
          <OrgNav orgId={org.id} role={org.role} waiting={pending.data ?? 0} />
        </aside>
        <div className="min-w-0 space-y-6 px-5 py-6 md:px-10 md:py-8">
          <div className="space-y-2 empty:hidden">
            <RunsStoppedBanner orgId={org.id} role={org.role} />
            {/* On the Overview the setup guide says it, as its first step. */}
            {pathname !== `/orgs/${org.id}` && <ConnectAiBanner orgId={org.id} role={org.role} />}
          </div>
          {children}
        </div>
      </div>
    </OrgProvider>
  );
}
