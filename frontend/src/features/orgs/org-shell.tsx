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
import { RunsStoppedBanner } from "@/features/orgs/runs-stopped-banner";
import { ApiError } from "@/lib/api-client";
import { useOrganization, usePendingApprovalCount } from "@/lib/api/queries";
import {
  ROLE_LABELS,
  canViewActivity,
  canViewApprovals,
  canViewIntegrations,
  canManageApiKeys,
  canViewUsage,
} from "@/lib/permissions";
import { cn } from "@/lib/utils";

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

  const tabs: { href: string; label: string; exact: boolean; count?: number }[] = [
    { href: `/orgs/${org.id}`, label: "Overview", exact: true },
    { href: `/orgs/${org.id}/agents`, label: "Agents", exact: false },
    { href: `/orgs/${org.id}/deployments`, label: "Deployments", exact: false },
    { href: `/orgs/${org.id}/schedules`, label: "Schedules", exact: false },
    { href: `/orgs/${org.id}/webhooks`, label: "Webhooks", exact: false },
    { href: `/orgs/${org.id}/runs`, label: "Runs", exact: false },
    ...(canViewApprovals(org.role)
      ? [
          {
            href: `/orgs/${org.id}/approvals`,
            label: "Approvals",
            exact: false,
            count: pending.data ?? 0,
          },
        ]
      : []),
    ...(canViewActivity(org.role)
      ? [{ href: `/orgs/${org.id}/activity`, label: "Activity", exact: false }]
      : []),
    ...(canViewUsage(org.role)
      ? [{ href: `/orgs/${org.id}/usage`, label: "Usage", exact: false }]
      : []),
    ...(canManageApiKeys(org.role)
      ? [{ href: `/orgs/${org.id}/api-keys`, label: "API keys", exact: false }]
      : []),
    ...(canViewIntegrations(org.role)
      ? [{ href: `/orgs/${org.id}/integrations`, label: "Integrations", exact: false }]
      : []),
    { href: `/orgs/${org.id}/members`, label: "Members", exact: true },
  ];

  return (
    <OrgProvider value={org}>
      <div className="space-y-8">
        <div className="space-y-4">
          <div className="flex flex-wrap items-center gap-3">
            <h1 className="text-2xl font-semibold tracking-tight">{org.name}</h1>
            <Badge variant={org.role === "owner" ? "default" : "muted"}>
              {ROLE_LABELS[org.role]}
            </Badge>
          </div>
          <nav aria-label="Organization" className="flex gap-1 border-b border-border">
            {tabs.map((tab) => {
              // Agents and Runs have nested pages (an agent, a run); the others are single pages.
              const active = tab.exact
                ? pathname === tab.href
                : pathname === tab.href || pathname.startsWith(`${tab.href}/`);
              return (
                <Link
                  key={tab.href}
                  href={tab.href}
                  aria-current={active ? "page" : undefined}
                  className={cn(
                    "-mb-px border-b-2 px-3 py-2 text-sm transition-colors",
                    active
                      ? "border-accent text-foreground"
                      : "border-transparent text-muted-foreground hover:text-foreground",
                  )}
                >
                  {tab.label}
                  {tab.count ? (
                    <>
                      <span
                        aria-hidden="true"
                        className="ml-1.5 rounded-full bg-accent px-1.5 py-0.5 text-xs font-medium text-background"
                      >
                        {tab.count}
                      </span>{" "}
                      <span className="sr-only">({tab.count} waiting)</span>
                    </>
                  ) : null}
                </Link>
              );
            })}
          </nav>
        </div>
        <RunsStoppedBanner orgId={org.id} role={org.role} />
        {/* On the Overview the setup guide says it, as its first step. */}
        {pathname !== `/orgs/${org.id}` && <ConnectAiBanner orgId={org.id} role={org.role} />}
        {children}
      </div>
    </OrgProvider>
  );
}
