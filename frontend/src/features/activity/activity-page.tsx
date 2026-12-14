"use client";

import { useState } from "react";
import Link from "next/link";

import { ErrorNotice } from "@/components/error-notice";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { describeActivity } from "@/features/activity/activity-words";
import { useCurrentOrg } from "@/features/orgs/org-context";
import { useActivity } from "@/lib/api/queries";
import type { ActivityAbout, ActivityItem } from "@/lib/api/types";
import { formatDay, formatTime } from "@/lib/format";
import { canViewActivity } from "@/lib/permissions";

type Filter = { about: ActivityAbout | null; label: string; none: string; hint: string };

const FILTERS: Filter[] = [
  {
    about: null,
    label: "Everything",
    none: "Nothing has happened yet",
    hint: "What your agents do, and what people change, will appear here.",
  },
  {
    about: "approvals",
    label: "Approvals",
    none: "No approvals yet",
    hint: "When an agent asks before it acts, the question and the answer appear here.",
  },
  {
    about: "runs",
    label: "Runs",
    none: "No runs yet",
    hint: "Each time an agent is started, and by what, appears here.",
  },
  {
    about: "settings",
    label: "People and settings",
    none: "No changes yet",
    hint: "Who joined, and what people set up or changed, appears here.",
  },
];

export function ActivityPage() {
  const org = useCurrentOrg();
  if (!canViewActivity(org.role)) {
    return (
      <Card className="max-w-2xl">
        <CardContent className="p-6 text-sm text-muted-foreground">
          Only owners, admins and developers can see activity.
        </CardContent>
      </Card>
    );
  }
  return <ActivityList orgId={org.id} />;
}

/** Entries arrive newest first, so a day is a stretch of neighbours. */
function byDay(items: ActivityItem[]): { day: string; items: ActivityItem[] }[] {
  const days: { day: string; items: ActivityItem[] }[] = [];
  for (const item of items) {
    const day = formatDay(item.at);
    const last = days.at(-1);
    if (last?.day === day) last.items.push(item);
    else days.push({ day, items: [item] });
  }
  return days;
}

function ActivityList({ orgId }: { orgId: string }) {
  const [filter, setFilter] = useState<Filter>(FILTERS[0]!);
  const activity = useActivity(orgId, filter.about);
  const items = activity.data?.pages.flatMap((page) => page.items) ?? [];

  return (
    <div className="max-w-4xl space-y-6">
      <div className="space-y-1">
        <h2 className="text-lg font-semibold">Activity</h2>
        <p className="text-sm text-muted-foreground">
          What your agents did, and who allowed it. Nobody can edit or delete this record.
        </p>
      </div>

      <div role="group" aria-label="Show" className="flex flex-wrap gap-2">
        {FILTERS.map((option) => (
          <Button
            key={option.label}
            variant={option.about === filter.about ? "secondary" : "ghost"}
            size="sm"
            aria-pressed={option.about === filter.about}
            onClick={() => setFilter(option)}
          >
            {option.label}
          </Button>
        ))}
      </div>

      <ErrorNotice error={activity.error} />
      {activity.isPending && !activity.error && <Spinner label="Loading activity" />}

      {activity.data && items.length === 0 && (
        <Card>
          <CardHeader>
            <CardTitle>{filter.none}</CardTitle>
            <CardDescription>{filter.hint}</CardDescription>
          </CardHeader>
        </Card>
      )}

      {byDay(items).map(({ day, items: entries }) => (
        <section key={day} aria-label={day} className="space-y-2">
          <h3 className="text-sm font-medium text-muted-foreground">{day}</h3>
          <ul className="divide-y divide-border border-y border-border">
            {entries.map((item) => (
              <Entry key={item.id} orgId={orgId} item={item} />
            ))}
          </ul>
        </section>
      ))}

      {activity.hasNextPage && (
        <Button
          variant="outline"
          size="sm"
          disabled={activity.isFetchingNextPage}
          onClick={() => void activity.fetchNextPage()}
        >
          {activity.isFetchingNextPage ? "Loading older activity…" : "Show older activity"}
        </Button>
      )}
    </div>
  );
}

function Entry({ orgId, item }: { orgId: string; item: ActivityItem }) {
  const { parts, link } = describeActivity(orgId, item);
  return (
    <li className="flex flex-wrap items-baseline gap-x-4 gap-y-1 py-3 text-sm sm:flex-nowrap">
      <time
        dateTime={item.at}
        className="w-full shrink-0 text-xs tabular-nums text-muted-foreground sm:w-16"
      >
        {formatTime(item.at)}
      </time>
      <p className="min-w-0 flex-1 break-words text-muted-foreground">
        {parts.map((part, index) =>
          typeof part === "string" ? (
            part
          ) : part.href ? (
            <Link
              key={index}
              href={part.href}
              className="font-medium text-foreground hover:text-accent"
            >
              {part.name}
            </Link>
          ) : (
            <span key={index} className="font-medium text-foreground">
              {part.name}
            </span>
          ),
        )}
      </p>
      {link && (
        <Link
          href={link.href}
          className={
            item.waiting
              ? buttonVariants({ size: "sm" })
              : "shrink-0 text-accent underline-offset-4 hover:underline"
          }
        >
          {link.label}
        </Link>
      )}
    </li>
  );
}
