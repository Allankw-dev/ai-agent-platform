"use client";

import { useState } from "react";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import { Select } from "@/components/ui/select";
import { TextareaField } from "@/components/ui/textarea";
import { useDebounced } from "@/features/schedules/use-debounced";
import { useDeployments, useSchedulePreview } from "@/lib/api/queries";
import type { CatchUpPolicy, Schedule, ScheduleChanges, ScheduleInput } from "@/lib/api/types";
import { formatDateTime, formatDateTimeInZone } from "@/lib/format";

const MAX_MESSAGE = 20_000;

function browserZone(): string {
  try {
    return Intl.DateTimeFormat().resolvedOptions().timeZone || "UTC";
  } catch {
    return "UTC";
  }
}

function knownZones(): string[] {
  try {
    return (
      (Intl as unknown as { supportedValuesOf?: (k: string) => string[] }).supportedValuesOf?.(
        "timeZone",
      ) ?? []
    );
  } catch {
    return [];
  }
}

type Props =
  | {
      mode: "create";
      orgId: string;
      onSubmit: (input: ScheduleInput) => void;
      pending: boolean;
      error: unknown;
      onClose: () => void;
    }
  | {
      mode: "edit";
      orgId: string;
      schedule: Schedule;
      onSubmit: (changes: ScheduleChanges) => void;
      pending: boolean;
      error: unknown;
      onClose: () => void;
    };

/** Create a schedule or change one, with the next runs shown on both clocks before saving. */
export function ScheduleForm(props: Props) {
  const { orgId, mode } = props;
  const initial = mode === "edit" ? props.schedule : null;
  const deployments = useDeployments(orgId, { limit: 100 });
  const [deploymentId, setDeploymentId] = useState("");
  const [name, setName] = useState(initial?.name ?? "");
  const [cron, setCron] = useState(initial?.cron ?? "0 9 * * MON-FRI");
  const [timezone, setTimezone] = useState(initial?.timezone ?? browserZone());
  const [message, setMessage] = useState(initial?.message ?? "");
  const [catchUp, setCatchUp] = useState<CatchUpPolicy>(initial?.catch_up ?? "skip");
  const [enabled, setEnabled] = useState(true);
  const [problem, setProblem] = useState<string | null>(null);

  const typed = useDebounced(`${cron.trim()}\n${timezone.trim()}`);
  const [settledCron, settledZone] = typed.split("\n");
  const preview = useSchedulePreview(
    orgId,
    settledCron,
    settledZone,
    !!settledCron && !!settledZone,
  );
  const previewIsCurrent = settledCron === cron.trim() && settledZone === timezone.trim();

  const choices = (deployments.data?.items ?? []).filter((d) => d.status !== "retired");

  function submit(event: React.FormEvent) {
    event.preventDefault();
    if (mode === "create" && !deploymentId) return setProblem("Choose the deployment to run.");
    if (!name.trim()) return setProblem("Give the schedule a name.");
    if (!cron.trim()) return setProblem("Write a cron expression, for example 0 9 * * MON-FRI.");
    if (!timezone.trim()) return setProblem("Choose a time zone, for example Africa/Nairobi.");
    if (!message.trim()) return setProblem("Write what the agent should be asked each time.");
    if (message.length > MAX_MESSAGE) return setProblem("Use at most 20,000 characters.");
    setProblem(null);

    if (props.mode === "create") {
      props.onSubmit({
        deployment_id: deploymentId,
        name: name.trim(),
        cron: cron.trim(),
        timezone: timezone.trim(),
        message,
        catch_up: catchUp,
        enabled,
      });
      return;
    }
    const changes: ScheduleChanges = {};
    if (name.trim() !== props.schedule.name) changes.name = name.trim();
    if (cron.trim() !== props.schedule.cron) changes.cron = cron.trim();
    if (timezone.trim() !== props.schedule.timezone) changes.timezone = timezone.trim();
    if (message !== props.schedule.message) changes.message = message;
    if (catchUp !== props.schedule.catch_up) changes.catch_up = catchUp;
    if (Object.keys(changes).length === 0) return setProblem("Nothing has changed.");
    props.onSubmit(changes);
  }

  return (
    <Card>
      <CardHeader>
        <CardTitle>{mode === "create" ? "New schedule" : "Edit schedule"}</CardTitle>
        <CardDescription>
          Runs a deployment at the times a cron expression gives, on the clock of a time zone.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <form onSubmit={submit} noValidate className="space-y-4">
          {mode === "create" && (
            <div className="space-y-1.5">
              <label htmlFor="schedule-deployment" className="text-sm font-medium">
                Deployment
              </label>
              <Select
                id="schedule-deployment"
                className="w-full"
                value={deploymentId}
                onChange={(event) => setDeploymentId(event.target.value)}
              >
                <option value="">Choose a deployment…</option>
                {choices.map((deployment) => (
                  <option key={deployment.id} value={deployment.id}>
                    {deployment.name} ({deployment.slug})
                  </option>
                ))}
              </Select>
            </div>
          )}
          <div className="space-y-1.5">
            <label htmlFor="schedule-name" className="text-sm font-medium">
              Name
            </label>
            <Input
              id="schedule-name"
              value={name}
              maxLength={200}
              onChange={(event) => setName(event.target.value)}
            />
          </div>
          <div className="grid gap-4 sm:grid-cols-2">
            <div className="space-y-1.5">
              <label htmlFor="schedule-cron" className="text-sm font-medium">
                Cron expression
              </label>
              <Input
                id="schedule-cron"
                className="font-mono"
                value={cron}
                maxLength={100}
                onChange={(event) => setCron(event.target.value)}
                aria-describedby="schedule-cron-hint"
              />
              <p id="schedule-cron-hint" className="text-xs text-muted-foreground">
                Minute, hour, day of month, month, day of week. Runs at least 5 minutes apart.
              </p>
            </div>
            <div className="space-y-1.5">
              <label htmlFor="schedule-zone" className="text-sm font-medium">
                Time zone
              </label>
              <Input
                id="schedule-zone"
                list="schedule-zones"
                value={timezone}
                maxLength={64}
                onChange={(event) => setTimezone(event.target.value)}
              />
              <datalist id="schedule-zones">
                {knownZones().map((zone) => (
                  <option key={zone} value={zone} />
                ))}
              </datalist>
            </div>
          </div>

          <div aria-live="polite" className="space-y-1 rounded-md border border-border p-3">
            <p className="text-sm font-medium">Next runs</p>
            {preview.isFetching && !preview.data && (
              <p className="text-sm text-muted-foreground">Checking the schedule…</p>
            )}
            {previewIsCurrent && preview.error && <ErrorNotice error={preview.error} />}
            {previewIsCurrent && preview.data && (
              <ul className="space-y-0.5 text-sm">
                {preview.data.moments.map((moment) => (
                  <li key={moment.utc}>
                    {formatDateTimeInZone(moment.utc, preview.data.timezone)}{" "}
                    <span className="text-muted-foreground">
                      ({preview.data.timezone}) · {formatDateTime(moment.utc)} your time
                    </span>
                  </li>
                ))}
              </ul>
            )}
          </div>

          <TextareaField
            id="schedule-message"
            label="What to ask the agent"
            rows={3}
            value={message}
            onChange={(event) => setMessage(event.target.value)}
          />

          <div className="space-y-1.5">
            <label htmlFor="schedule-catch-up" className="text-sm font-medium">
              If runs are missed
            </label>
            <Select
              id="schedule-catch-up"
              className="w-full"
              value={catchUp}
              onChange={(event) => setCatchUp(event.target.value as CatchUpPolicy)}
            >
              <option value="skip">Record them as missed and wait for the next one</option>
              <option value="run_once">Run once to catch up</option>
            </Select>
            <p className="text-xs text-muted-foreground">
              Moments pass unnoticed only if the scheduler was not running. They are always listed.
            </p>
          </div>

          {mode === "create" && (
            <label className="flex items-center gap-2 text-sm">
              <input
                type="checkbox"
                checked={enabled}
                onChange={(event) => setEnabled(event.target.checked)}
              />
              Start running straight away
            </label>
          )}

          {problem && (
            <p role="alert" className="text-sm text-danger">
              {problem}
            </p>
          )}
          <ErrorNotice error={props.error} />
          <div className="flex gap-2">
            <Button type="submit" disabled={props.pending}>
              {props.pending ? "Saving…" : mode === "create" ? "Create schedule" : "Save changes"}
            </Button>
            <Button type="button" variant="ghost" onClick={props.onClose}>
              Cancel
            </Button>
          </div>
        </form>
      </CardContent>
    </Card>
  );
}
