"use client";

import { useState } from "react";
import Link from "next/link";
import { useParams, useRouter } from "next/navigation";

import { ErrorNotice } from "@/components/error-notice";
import { Badge } from "@/components/ui/badge";
import { Button, buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { SecretReveal } from "@/features/api-keys/secret-reveal";
import { useCurrentOrg } from "@/features/orgs/org-context";
import { RunStatusBadge } from "@/features/runs/run-status-badge";
import { HowToSend, SIGNING_SECRET_DESCRIPTION } from "@/features/webhooks/sending";
import { WebhookForm } from "@/features/webhooks/webhook-form";
import { ApiError } from "@/lib/api-client";
import {
  useDeleteWebhook,
  useRotateWebhookSecret,
  useSetWebhookEnabled,
  useUpdateWebhook,
  useWebhook,
  useWebhookDeliveries,
} from "@/lib/api/queries";
import { formatDateTime } from "@/lib/format";
import { canManageWebhooks } from "@/lib/permissions";

const DANGER = "border-danger/40 text-danger hover:bg-danger/10";
const PAGE_SIZE = 20;

export function WebhookDetailPage() {
  const org = useCurrentOrg();
  const router = useRouter();
  const { webhookId } = useParams<{ webhookId: string }>();
  const webhook = useWebhook(org.id, webhookId);
  const update = useUpdateWebhook(org.id, webhookId);
  const toggle = useSetWebhookEnabled(org.id, webhookId);
  const rotate = useRotateWebhookSecret(org.id, webhookId);
  const remove = useDeleteWebhook(org.id, webhookId);
  const [editing, setEditing] = useState(false);
  const [confirming, setConfirming] = useState<"rotate" | "delete" | null>(null);
  // A rotated secret, held only here until the person says they saved it.
  const [secret, setSecret] = useState<string | null>(null);
  const mayManage = canManageWebhooks(org.role);

  if (webhook.isPending && !webhook.error) return <Spinner label="Loading webhook" />;
  if (webhook.error instanceof ApiError && webhook.error.status === 404) {
    return (
      <Card className="max-w-lg">
        <CardHeader>
          <CardTitle>Webhook not found</CardTitle>
          <CardDescription>
            It may have been deleted, or belong to another organization.
          </CardDescription>
          <div className="pt-4">
            <Link
              href={`/orgs/${org.id}/webhooks`}
              className={buttonVariants({ variant: "outline" })}
            >
              Back to webhooks
            </Link>
          </div>
        </CardHeader>
      </Card>
    );
  }
  if (webhook.error || !webhook.data) return <ErrorNotice error={webhook.error} />;
  const w = webhook.data;

  return (
    <div className="max-w-3xl space-y-6">
      <div className="space-y-2">
        <Link
          href={`/orgs/${org.id}/webhooks`}
          className="text-sm text-muted-foreground hover:text-foreground"
        >
          ← Webhooks
        </Link>
        <div className="flex flex-wrap items-center gap-3">
          <h2 className="text-xl font-semibold">{w.name}</h2>
          <Badge variant={w.enabled ? "success" : "muted"}>{w.enabled ? "On" : "Off"}</Badge>
        </div>
        <p className="text-sm text-muted-foreground">
          Runs{" "}
          <Link href={`/orgs/${org.id}/deployments/${w.deployment_id}`} className="underline">
            {w.deployment_name}
          </Link>{" "}
          · up to {w.effective_rate_limit_per_minute} deliveries a minute
        </p>
      </div>

      {secret && (
        <SecretReveal
          title="New signing secret"
          secret={secret}
          noun="secret"
          description={SIGNING_SECRET_DESCRIPTION}
          testId="webhook-secret"
          onDone={() => setSecret(null)}
        />
      )}

      <Card>
        <CardContent className="space-y-4 p-6 text-sm">
          <dl className="grid grid-cols-[max-content_1fr] gap-x-4 gap-y-1">
            <dt className="font-medium">Accepted</dt>
            <dd>{w.accepted_total} (each started a run)</dd>
            <dt className="font-medium">Rejected</dt>
            <dd>{w.rejected_total} (bad signature or time)</dd>
            <dt className="font-medium">Refused</dt>
            <dd>{w.refused_total} (genuine, but no run could start: paused, stopped, quota)</dd>
            <dt className="font-medium">Last delivery</dt>
            <dd>{w.last_delivery_at ? formatDateTime(w.last_delivery_at) : "None yet"}</dd>
            <dt className="font-medium">Secret set</dt>
            <dd>{formatDateTime(w.secret_rotated_at)}</dd>
          </dl>
          <div>
            <p className="font-medium">What it asks the agent</p>
            <p className="mt-1 whitespace-pre-wrap rounded-md border border-border bg-muted p-3">
              {w.instruction}
            </p>
          </div>
        </CardContent>
      </Card>

      <Card>
        <CardHeader>
          <CardTitle>Sending events</CardTitle>
        </CardHeader>
        <CardContent>
          <HowToSend path={w.path} />
        </CardContent>
      </Card>

      {mayManage && (
        <Card>
          <CardHeader>
            <CardTitle>Manage</CardTitle>
          </CardHeader>
          <CardContent className="space-y-3">
            <ErrorNotice error={toggle.error ?? rotate.error ?? remove.error} />
            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                disabled={toggle.isPending}
                onClick={() => toggle.mutate(!w.enabled)}
              >
                {w.enabled ? "Switch off" : "Switch on"}
              </Button>
              {!editing && (
                <Button type="button" variant="outline" onClick={() => setEditing(true)}>
                  Edit
                </Button>
              )}
              <Button type="button" variant="outline" onClick={() => setConfirming("rotate")}>
                Rotate secret
              </Button>
              <Button
                type="button"
                variant="outline"
                className={DANGER}
                onClick={() => setConfirming("delete")}
              >
                Delete
              </Button>
            </div>
            {confirming === "rotate" && (
              <div className="space-y-2 text-sm">
                <p>
                  Make a new secret? The current one stops working at once, so deliveries fail until
                  the sender uses the new one.
                </p>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    disabled={rotate.isPending}
                    onClick={() =>
                      rotate.mutate(undefined, {
                        onSuccess: (rotated) => {
                          setConfirming(null);
                          setSecret(rotated.secret);
                        },
                      })
                    }
                  >
                    {rotate.isPending ? "Rotating…" : "Yes, rotate it"}
                  </Button>
                  <Button type="button" variant="ghost" onClick={() => setConfirming(null)}>
                    Keep the current one
                  </Button>
                </div>
              </div>
            )}
            {confirming === "delete" && (
              <div className="space-y-2 text-sm">
                <p>
                  Delete this webhook? Its address stops working. Runs it already started are kept.
                </p>
                <div className="flex gap-2">
                  <Button
                    type="button"
                    variant="outline"
                    className={DANGER}
                    disabled={remove.isPending}
                    onClick={() =>
                      remove.mutate(undefined, {
                        onSuccess: () => router.push(`/orgs/${org.id}/webhooks`),
                      })
                    }
                  >
                    {remove.isPending ? "Deleting…" : "Yes, delete it"}
                  </Button>
                  <Button type="button" variant="ghost" onClick={() => setConfirming(null)}>
                    Keep it
                  </Button>
                </div>
              </div>
            )}
          </CardContent>
        </Card>
      )}

      {editing && (
        <WebhookForm
          mode="edit"
          orgId={org.id}
          webhook={w}
          pending={update.isPending}
          error={update.error}
          onClose={() => setEditing(false)}
          onSubmit={(changes) => update.mutate(changes, { onSuccess: () => setEditing(false) })}
        />
      )}

      <Deliveries orgId={org.id} webhookId={w.id} />
    </div>
  );
}

/** Events that started a run, newest first. Ids and times only, never what was delivered. */
function Deliveries({ orgId, webhookId }: { orgId: string; webhookId: string }) {
  const [limit, setLimit] = useState(PAGE_SIZE);
  const deliveries = useWebhookDeliveries(orgId, webhookId, limit);
  return (
    <Card>
      <CardHeader>
        <CardTitle>Deliveries</CardTitle>
        <CardDescription>
          Events that started a run, kept for a few days. Rejected and refused deliveries are only
          counted.
        </CardDescription>
      </CardHeader>
      <CardContent className="space-y-4">
        <ErrorNotice error={deliveries.error} />
        {deliveries.isPending && !deliveries.error && <Spinner label="Loading deliveries" />}
        {deliveries.data && deliveries.data.items.length === 0 && (
          <p className="text-sm text-muted-foreground">Nothing has been delivered yet.</p>
        )}
        {deliveries.data && deliveries.data.items.length > 0 && (
          <ul className="divide-y divide-border rounded-lg border border-border">
            {deliveries.data.items.map((delivery) => (
              <li key={delivery.id} className="flex flex-wrap items-center gap-3 px-4 py-3 text-sm">
                <span>{formatDateTime(delivery.received_at)}</span>
                <span className="font-mono text-xs">{delivery.event_id}</span>
                {delivery.run_status && <RunStatusBadge status={delivery.run_status} />}
                <Link href={`/orgs/${orgId}/runs/${delivery.run_id}`} className="text-xs underline">
                  View run
                </Link>
              </li>
            ))}
          </ul>
        )}
        {deliveries.data && deliveries.data.total > deliveries.data.items.length && (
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
