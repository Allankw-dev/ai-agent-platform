"use client";

import { useState } from "react";
import Link from "next/link";

import { ErrorNotice } from "@/components/error-notice";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Select } from "@/components/ui/select";
import { Spinner } from "@/components/ui/spinner";
import { useCurrentOrg } from "@/features/orgs/org-context";
import {
  useApprovalSettings,
  useIntegrations,
  useSaveApprovalSettings,
  useTestApprovalAlert,
} from "@/lib/api/queries";
import type { ApprovalSettings, Integration } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { canDecideApprovals } from "@/lib/permissions";

const INTEGRATION_LIMIT = 100;

type Place = { integrationId: string; channel: string; label: string };

const placeKey = (place: { integrationId: string; channel: string }) =>
  `${place.integrationId}|${place.channel}`;

/** Every channel an alert could go to: those of Slack integrations that can post right now. */
function placesIn(integrations: Integration[]): Place[] {
  return integrations
    .filter((i) => i.provider === "slack" && i.status === "active" && i.has_credential)
    .flatMap((i) => {
      const channels = Array.isArray(i.config.allowed_channels) ? i.config.allowed_channels : [];
      return channels.map((channel) => ({
        integrationId: i.id,
        channel: String(channel),
        label: `${i.name} · ${String(channel)}`,
      }));
    });
}

export function ApprovalSettingsPage() {
  const org = useCurrentOrg();
  if (!canDecideApprovals(org.role)) {
    return (
      <Card className="max-w-2xl">
        <CardContent className="p-6 text-sm text-muted-foreground">
          Only owners and admins can change the approval settings.
        </CardContent>
      </Card>
    );
  }
  return <Loader orgId={org.id} />;
}

function Loader({ orgId }: { orgId: string }) {
  const settings = useApprovalSettings(orgId);
  const integrations = useIntegrations(orgId, INTEGRATION_LIMIT);
  const error = settings.error ?? integrations.error;

  return (
    <div className="max-w-2xl space-y-6">
      <Link
        href={`/orgs/${orgId}/approvals`}
        className="text-sm text-muted-foreground hover:text-foreground"
      >
        ← All approvals
      </Link>
      <h2 className="text-lg font-semibold">Approval settings</h2>
      <ErrorNotice error={error} />
      {!error && (!settings.data || !integrations.data) && (
        <Spinner label="Loading approval settings" />
      )}
      {settings.data && integrations.data && (
        <SettingsForm
          orgId={orgId}
          settings={settings.data}
          places={placesIn(integrations.data.items)}
        />
      )}
    </div>
  );
}

function SettingsForm({
  orgId,
  settings,
  places,
}: {
  orgId: string;
  settings: ApprovalSettings;
  places: Place[];
}) {
  const save = useSaveApprovalSettings(orgId);
  const test = useTestApprovalAlert(orgId);

  const savedPlace = settings.slack && {
    integrationId: settings.slack.integration_id,
    channel: settings.slack.channel,
    label: `${settings.slack.integration_name} · ${settings.slack.channel}`,
  };
  const savedKey = savedPlace ? placeKey(savedPlace) : "";
  // The saved channel stays visible even if its integration can no longer post there.
  const options =
    savedPlace && !places.some((place) => placeKey(place) === savedKey)
      ? [savedPlace, ...places]
      : places;

  const [selected, setSelected] = useState(savedKey);
  const [separate, setSeparate] = useState(settings.require_separate_approver);
  const changed = selected !== savedKey || separate !== settings.require_separate_approver;
  const busy = save.isPending || test.isPending;

  function edit(change: () => void) {
    save.reset();
    test.reset();
    change();
  }

  function submit() {
    const place = options.find((option) => placeKey(option) === selected);
    test.reset();
    save.mutate({
      require_separate_approver: separate,
      slack: place ? { integration_id: place.integrationId, channel: place.channel } : null,
    });
  }

  return (
    <form
      className="space-y-6"
      onSubmit={(event) => {
        event.preventDefault();
        submit();
      }}
    >
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Slack alerts</CardTitle>
          <CardDescription>
            Post a message when an agent is waiting for a decision. It names the agent and the tool
            and links to the request. What the agent wants to send is never included.
          </CardDescription>
        </CardHeader>
        <CardContent className="space-y-4">
          <div className="flex flex-col gap-1.5">
            <label htmlFor="alert-channel" className="text-sm font-medium">
              Send alerts to
            </label>
            <Select
              id="alert-channel"
              value={selected}
              disabled={busy}
              onChange={(event) => edit(() => setSelected(event.target.value))}
            >
              <option value="">Nowhere (alerts off)</option>
              {options.map((place) => (
                <option key={placeKey(place)} value={placeKey(place)}>
                  {place.label}
                </option>
              ))}
            </Select>
          </div>
          {options.length === 0 && (
            <p className="text-sm text-muted-foreground">
              No Slack channel is ready yet. Add a Slack integration with a bot token and at least
              one allowed channel under{" "}
              <Link href={`/orgs/${orgId}/integrations`} className="text-accent hover:underline">
                Integrations
              </Link>
              .
            </p>
          )}
          {settings.slack?.last_error && !test.error && (
            <Alert variant="error">
              The latest alert did not arrive
              {settings.slack.last_attempt_at
                ? ` (${formatDateTime(settings.slack.last_attempt_at)})`
                : ""}
              . {settings.slack.last_error}
            </Alert>
          )}
          <ErrorNotice error={test.error} />
          {test.isSuccess && <Alert variant="success">Test message sent. Check the channel.</Alert>}
          {settings.slack && (
            <Button
              type="button"
              variant="outline"
              size="sm"
              disabled={busy || selected !== savedKey}
              onClick={() => {
                save.reset();
                test.mutate();
              }}
            >
              {test.isPending ? "Sending…" : "Send a test message"}
            </Button>
          )}
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle className="text-base">Who may approve</CardTitle>
          <CardDescription>
            When this is on, the person who started a run cannot approve what it asks to do. They
            can still reject it. You need at least two owners or admins, or nobody can approve the
            runs an owner or admin starts. Runs started by a schedule, a webhook or an API key can
            be approved by any owner or admin.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <label className="flex items-center gap-2 text-sm">
            <input
              type="checkbox"
              checked={separate}
              disabled={busy}
              onChange={(event) => edit(() => setSeparate(event.target.checked))}
            />
            Require a different person to approve
          </label>
        </CardContent>
      </Card>

      <ErrorNotice error={save.error} />
      {save.isSuccess && !changed && <Alert variant="success">Saved.</Alert>}
      <Button type="submit" disabled={busy || !changed}>
        {save.isPending ? "Saving…" : "Save"}
      </Button>
    </form>
  );
}
