"use client";

import { useState } from "react";
import Link from "next/link";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { FireOutcomeBadge } from "@/features/schedules/fire-outcome-badge";
import { useScheduleFires } from "@/lib/api/queries";
import { formatDateTimeInZone } from "@/lib/format";

const PAGE_SIZE = 20;

type Props = { orgId: string; scheduleId: string; timezone: string };

/** What happened at each moment, newest first. Nothing that was due is left out. */
export function FireHistory({ orgId, scheduleId, timezone }: Props) {
  const [limit, setLimit] = useState(PAGE_SIZE);
  const fires = useScheduleFires(orgId, scheduleId, limit);

  return (
    <Card>
      <CardHeader>
        <CardTitle>History</CardTitle>
        <CardDescription>
          Each moment the schedule was due, and what came of it. Times are on the schedule&apos;s
          clock ({timezone}).
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <ErrorNotice error={fires.error} />
        {fires.isPending && !fires.error && <Spinner label="Loading history" />}
        {fires.data && fires.data.items.length === 0 && (
          <p className="text-sm text-muted-foreground">It has not been due yet.</p>
        )}
        {fires.data && fires.data.items.length > 0 && (
          <ul className="divide-y divide-border rounded-lg border border-border">
            {fires.data.items.map((fire) => (
              <li key={fire.id} className="space-y-0.5 px-4 py-3">
                <p className="flex flex-wrap items-center gap-2 text-sm font-medium">
                  {formatDateTimeInZone(fire.scheduled_for, timezone)}
                  <FireOutcomeBadge outcome={fire.outcome} />
                  {fire.run_id && (
                    <Link
                      href={`/orgs/${orgId}/runs/${fire.run_id}`}
                      className="text-xs font-normal underline"
                    >
                      View run
                    </Link>
                  )}
                </p>
                {fire.message && <p className="text-sm text-muted-foreground">{fire.message}</p>}
              </li>
            ))}
          </ul>
        )}
        {fires.data && fires.data.total > fires.data.items.length && (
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
