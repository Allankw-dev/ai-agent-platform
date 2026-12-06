"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { ErrorNotice } from "@/components/error-notice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { useCurrentOrg } from "@/features/orgs/org-context";
import { FireOutcomeBadge } from "@/features/schedules/fire-outcome-badge";
import { ScheduleForm } from "@/features/schedules/schedule-form";
import { useCreateSchedule, useSchedules } from "@/lib/api/queries";
import { formatDateTime, formatDateTimeInZone } from "@/lib/format";
import { canManageSchedules } from "@/lib/permissions";

const PAGE_SIZE = 20;

export function SchedulesListPage() {
  const org = useCurrentOrg();
  const router = useRouter();
  const mayManage = canManageSchedules(org.role);
  const [limit, setLimit] = useState(PAGE_SIZE);
  const [creating, setCreating] = useState(false);
  const schedules = useSchedules(org.id, { limit });
  const create = useCreateSchedule(org.id);

  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h2 className="text-lg font-semibold">Schedules</h2>
          <p className="text-sm text-muted-foreground">
            A schedule runs a deployment at times you set, on the clock of a time zone. Every moment
            is recorded, including the ones that were missed or could not start.
          </p>
        </div>
        {mayManage && !creating && (
          <Button type="button" onClick={() => setCreating(true)}>
            New schedule
          </Button>
        )}
      </div>

      {creating && (
        <ScheduleForm
          mode="create"
          orgId={org.id}
          pending={create.isPending}
          error={create.error}
          onClose={() => setCreating(false)}
          onSubmit={(input) =>
            create.mutate(input, {
              onSuccess: (schedule) => router.push(`/orgs/${org.id}/schedules/${schedule.id}`),
            })
          }
        />
      )}

      <ErrorNotice error={schedules.error} />
      {schedules.isPending && !schedules.error && <Spinner label="Loading schedules" />}
      {schedules.data && schedules.data.items.length === 0 && (
        <Card>
          <CardHeader>
            <CardTitle>No schedules yet</CardTitle>
            <CardDescription>
              {mayManage
                ? "Create one to run a deployment every morning, every hour, or whenever you need."
                : "Owners, admins and developers can create schedules."}
            </CardDescription>
          </CardHeader>
        </Card>
      )}
      {schedules.data && schedules.data.items.length > 0 && (
        <Card>
          <CardContent className="p-0">
            <ul className="divide-y divide-border">
              {schedules.data.items.map((schedule) => (
                <li key={schedule.id}>
                  <Link
                    href={`/orgs/${org.id}/schedules/${schedule.id}`}
                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 hover:bg-muted/40"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <p className="text-sm font-medium">{schedule.name}</p>
                      <p className="text-xs text-muted-foreground">
                        <span className="font-mono">{schedule.cron}</span> · {schedule.timezone} ·{" "}
                        {schedule.deployment_name}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {schedule.next_fire_at
                          ? `Next ${formatDateTimeInZone(schedule.next_fire_at, schedule.timezone)} (${formatDateTime(schedule.next_fire_at)} your time)`
                          : "Switched off"}
                      </p>
                    </div>
                    <div className="flex items-center gap-2">
                      {schedule.last_fire && (
                        <FireOutcomeBadge outcome={schedule.last_fire.outcome} />
                      )}
                      <Badge variant={schedule.enabled ? "success" : "muted"}>
                        {schedule.enabled ? "On" : "Off"}
                      </Badge>
                    </div>
                  </Link>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      {schedules.data && schedules.data.total > schedules.data.items.length && (
        <Button variant="outline" size="sm" onClick={() => setLimit((value) => value + PAGE_SIZE)}>
          Show more
        </Button>
      )}
    </div>
  );
}
