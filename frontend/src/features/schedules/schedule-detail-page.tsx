"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";

import { ErrorNotice } from "@/components/error-notice";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { useCurrentOrg } from "@/features/orgs/org-context";
import { FireHistory } from "@/features/schedules/fire-history";
import { ScheduleForm } from "@/features/schedules/schedule-form";
import { ApiError } from "@/lib/api-client";
import {
  useDeleteSchedule,
  useSchedule,
  useSetScheduleEnabled,
  useUpdateSchedule,
} from "@/lib/api/queries";
import { formatDateTime, formatDateTimeInZone } from "@/lib/format";
import { canManageSchedules } from "@/lib/permissions";

const DANGER = "border-danger/40 text-danger hover:bg-danger/10";

export function ScheduleDetailPage() {
  const org = useCurrentOrg();
  const router = useRouter();
  const { scheduleId } = useParams<{ scheduleId: string }>();
  const schedule = useSchedule(org.id, scheduleId);
  const update = useUpdateSchedule(org.id, scheduleId);
  const toggle = useSetScheduleEnabled(org.id, scheduleId);
  const remove = useDeleteSchedule(org.id, scheduleId);
  const [editing, setEditing] = useState(false);
  const [confirmingDelete, setConfirmingDelete] = useState(false);
  const mayManage = canManageSchedules(org.role);

  if (schedule.isPending && !schedule.error) return <Spinner label="Loading schedule" />;
  if (schedule.error instanceof ApiError && schedule.error.status === 404) {
    return (
      <Card className="max-w-lg">
        <CardHeader>
          <CardTitle>Schedule not found</CardTitle>
          <CardDescription>
            It may have been deleted, or belong to another organization.
          </CardDescription>
          <div className="pt-4">
            <Link
              href={`/orgs/${org.id}/schedules`}
              className={buttonVariants({ variant: "outline" })}
            >
              Back to schedules
            </Link>
          </div>
        </CardHeader>
      </Card>
    );
  }
  if (schedule.error || !schedule.data) return <ErrorNotice error={schedule.error} />;
  const s = schedule.data;

  return (
    <div className="max-w-3xl space-y-6">
      <div className="space-y-2">
        <Link
          href={`/orgs/${org.id}/schedules`}
          className="text-sm text-muted-foreground hover:text-foreground"
        >
          ← Schedules
        </Link>
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-xl font-semibold">{s.name}</h2>
          <Badge variant={s.enabled ? "success" : "muted"}>{s.enabled ? "On" : "Off"}</Badge>
        </div>
        <p className="text-sm text-muted-foreground">
          Runs{" "}
          <Link href={`/orgs/${org.id}/deployments/${s.deployment_id}`} className="underline">
            {s.deployment_name}
          </Link>{" "}
          · <span className="font-mono">{s.cron}</span> · {s.timezone}
        </p>
      </div>

      <Card>
        <CardContent className="space-y-3 p-6 text-sm">
          <p>
            <span className="font-medium">Next run: </span>
            {s.next_fire_at ? (
              <>
                {formatDateTimeInZone(s.next_fire_at, s.timezone)} ({s.timezone}) ·{" "}
                {formatDateTime(s.next_fire_at)} your time
              </>
            ) : (
              "None while it is switched off."
            )}
          </p>
          <p>
            <span className="font-medium">If runs are missed: </span>
            {s.catch_up === "run_once"
              ? "run once to catch up."
              : "record them as missed and wait for the next one."}
            {s.missed_total > 0 && ` ${s.missed_total} missed so far.`}
          </p>
          <div>
            <p className="font-medium">What it asks the agent</p>
            <p className="mt-1 whitespace-pre-wrap rounded-md border border-border bg-muted p-3">
              {s.message}
            </p>
          </div>
        </CardContent>
      </Card>

      {mayManage && (
        <Card>
          <CardHeader>
            <CardTitle>Manage</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <ErrorNotice error={toggle.error ?? remove.error} />
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={toggle.isPending}
                onClick={() => toggle.mutate(!s.enabled)}
              >
                {s.enabled ? "Switch off" : "Switch on"}
              </Button>
              {!editing && (
                <Button type="button" variant="outline" onClick={() => setEditing(true)}>
                  Edit
                </Button>
              )}
              {!confirmingDelete ? (
                <Button
                  type="button"
                  variant="outline"
                  className={DANGER}
                  onClick={() => setConfirmingDelete(true)}
                >
                  Delete
                </Button>
              ) : (
                <>
                  <Button
                    type="button"
                    variant="outline"
                    className={DANGER}
                    disabled={remove.isPending}
                    onClick={() =>
                      remove.mutate(undefined, {
                        onSuccess: () => router.push(`/orgs/${org.id}/schedules`),
                      })
                    }
                  >
                    {remove.isPending ? "Deleting…" : "Yes, delete it"}
                  </Button>
                  <Button type="button" variant="ghost" onClick={() => setConfirmingDelete(false)}>
                    Keep it
                  </Button>
                </>
              )}
            </div>
            {confirmingDelete && (
              <p className="text-sm">
                Delete this schedule and its history? Runs it already started are kept.
              </p>
            )}
          </CardContent>
        </Card>
      )}

      {editing && (
        <ScheduleForm
          mode="edit"
          orgId={org.id}
          schedule={s}
          pending={update.isPending}
          error={update.error}
          onClose={() => setEditing(false)}
          onSubmit={(changes) => update.mutate(changes, { onSuccess: () => setEditing(false) })}
        />
      )}

      <FireHistory orgId={org.id} scheduleId={s.id} timezone={s.timezone} />
    </div>
  );
}
