"use client";

import Link from "next/link";

import { ErrorNotice } from "@/components/error-notice";
import { Spinner } from "@/components/ui/spinner";
import { summarizeAction } from "@/features/approvals/approval-format";
import { useCurrentOrg } from "@/features/orgs/org-context";
import { SetupGuide } from "@/features/orgs/setup-guide";
import { RunStatusBadge } from "@/features/runs/run-status-badge";
import { useAgents, useApprovals, useRuns, useUsage } from "@/lib/api/queries";
import { formatDateTime } from "@/lib/format";
import { canManageAgents, canViewApprovals, canViewUsage } from "@/lib/permissions";

const number = (value: number) => value.toLocaleString("en");

function Panel({
  title,
  action,
  className,
  children,
}: {
  title: string;
  action?: React.ReactNode;
  className?: string;
  children: React.ReactNode;
}) {
  return (
    <section
      aria-label={title}
      className={`min-w-0 rounded-2xl border border-border bg-card p-5 ${className ?? ""}`}
    >
      <div className="mb-4 flex items-center justify-between gap-3">
        <h3 className="font-semibold">{title}</h3>
        {action}
      </div>
      {children}
    </section>
  );
}

const rowLink =
  "flex min-w-0 items-center justify-between gap-3 rounded-lg px-2 py-2 -mx-2 hover:bg-muted focus-visible:bg-muted";

function Waiting({ orgId }: { orgId: string }) {
  const approvals = useApprovals(orgId, { status: "pending", limit: 5 });
  const items = approvals.data?.items ?? [];
  return (
    <Panel
      title="Waiting for you"
      className={items.length > 0 ? "border-waiting/50" : undefined}
      action={
        <Link
          href={`/orgs/${orgId}/approvals`}
          className="text-sm text-muted-foreground hover:text-foreground"
        >
          All approvals
        </Link>
      }
    >
      <ErrorNotice error={approvals.error} />
      {approvals.isPending ? (
        <Spinner label="Loading approvals" />
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">
          Nothing is waiting. When an agent asks before it acts, it shows up here.
        </p>
      ) : (
        <ul className="space-y-1">
          {items.map((item) => (
            <li key={item.id}>
              <Link href={`/orgs/${orgId}/approvals/${item.id}`} className={rowLink}>
                <span className="min-w-0">
                  <span className="block truncate text-sm font-medium">
                    {item.tool_name ?? item.tool_key}
                  </span>
                  <span className="block truncate text-xs text-muted-foreground">
                    {item.agent_name} · {summarizeAction(item.tool_key, item.proposed_input)}
                  </span>
                </span>
                <span className="shrink-0 rounded-full bg-waiting px-3 py-1 text-xs font-medium text-waiting-foreground">
                  Review
                  <span className="sr-only"> {item.tool_name ?? item.tool_key}</span>
                </span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function LatestRuns({ orgId }: { orgId: string }) {
  const runs = useRuns(orgId, { limit: 5 });
  const items = runs.data?.items ?? [];
  return (
    <Panel
      title="Latest runs"
      action={
        <Link
          href={`/orgs/${orgId}/runs`}
          className="text-sm text-muted-foreground hover:text-foreground"
        >
          All runs
        </Link>
      }
    >
      <ErrorNotice error={runs.error} />
      {runs.isPending ? (
        <Spinner label="Loading runs" />
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">No runs yet. Try an agent to see one here.</p>
      ) : (
        <ul className="space-y-1">
          {items.map((run) => (
            <li key={run.id} className="flex items-center gap-3">
              <Link href={`/orgs/${orgId}/runs/${run.id}`} className={`${rowLink} flex-1`}>
                <span className="min-w-0">
                  <span className="block truncate text-sm font-medium">{run.agent_name}</span>
                  <span className="block text-xs text-muted-foreground">
                    {formatDateTime(run.created_at)}
                  </span>
                </span>
              </Link>
              <RunStatusBadge status={run.status} />
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

function Today({ orgId }: { orgId: string }) {
  const usage = useUsage(orgId, 1);
  const data = usage.data;
  return (
    <Panel
      title="Today"
      action={
        <Link
          href={`/orgs/${orgId}/usage`}
          className="text-sm text-muted-foreground hover:text-foreground"
        >
          Usage
        </Link>
      }
    >
      <ErrorNotice error={usage.error} />
      {!data ? usage.isPending && <Spinner label="Loading usage" /> : <TodayFigures usage={data} />}
    </Panel>
  );
}

function TodayFigures({ usage }: { usage: NonNullable<ReturnType<typeof useUsage>["data"]> }) {
  const { today, limits } = usage;
  const used = today.input_tokens + today.output_tokens;
  const quota = limits.daily_token_quota;
  const percent = quota > 0 ? Math.min(100, Math.round((used / quota) * 100)) : 0;
  return (
    <div className="space-y-4">
      <div className="space-y-2">
        <p className="text-sm">
          <span className="block text-2xl font-semibold tabular-nums">
            {used > 0 && percent === 0 ? "Under 1%" : `${percent}%`}
          </span>
          <span className="block text-muted-foreground">
            {number(used)} of {number(quota)} tokens
          </span>
        </p>
        <div
          role="progressbar"
          aria-label="Tokens used today"
          aria-valuemin={0}
          aria-valuemax={100}
          aria-valuenow={percent}
          className="h-2 w-full overflow-hidden rounded-full bg-muted"
        >
          <div
            className="h-full bg-primary transition-[width] duration-500 motion-reduce:transition-none"
            style={{ width: `${percent}%` }}
          />
        </div>
      </div>
      <p className="text-sm text-muted-foreground">
        {today.busy_runs} of {limits.max_concurrent_runs} runs going now
      </p>
    </div>
  );
}

function Agents({ orgId, canCreate }: { orgId: string; canCreate: boolean }) {
  const agents = useAgents(orgId, { limit: 6 });
  const items = agents.data?.items ?? [];
  return (
    <Panel
      title="Agents"
      action={
        canCreate && (
          <Link
            href={`/orgs/${orgId}/agents/new`}
            className="rounded-full bg-primary px-3 py-1 text-sm font-medium text-primary-foreground hover:bg-primary/90"
          >
            New agent
          </Link>
        )
      }
    >
      <ErrorNotice error={agents.error} />
      {agents.isPending ? (
        <Spinner label="Loading agents" />
      ) : items.length === 0 ? (
        <p className="text-sm text-muted-foreground">No agents yet.</p>
      ) : (
        <ul className="grid grid-cols-1 gap-1 sm:grid-cols-2">
          {items.map((agent) => (
            <li key={agent.id}>
              <Link href={`/orgs/${orgId}/agents/${agent.id}`} className={rowLink}>
                <span className="truncate text-sm font-medium">{agent.name}</span>
              </Link>
            </li>
          ))}
        </ul>
      )}
    </Panel>
  );
}

export function OrgOverview() {
  const org = useCurrentOrg();
  return (
    <div className="space-y-6">
      <h2 className="page-title">Overview</h2>
      <SetupGuide orgId={org.id} role={org.role} />
      <div className="grid grid-cols-1 gap-4 lg:grid-cols-2">
        {canViewApprovals(org.role) && <Waiting orgId={org.id} />}
        {canViewUsage(org.role) && <Today orgId={org.id} />}
        <LatestRuns orgId={org.id} />
        <Agents orgId={org.id} canCreate={canManageAgents(org.role)} />
      </div>
    </div>
  );
}
