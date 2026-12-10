"use client";

import { useState } from "react";
import Link from "next/link";
import { useRouter } from "next/navigation";

import { ErrorNotice } from "@/components/error-notice";
import { Badge } from "@/components/ui/badge";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { SecretReveal } from "@/features/api-keys/secret-reveal";
import { useCurrentOrg } from "@/features/orgs/org-context";
import { SIGNING_SECRET_DESCRIPTION } from "@/features/webhooks/sending";
import { WebhookForm } from "@/features/webhooks/webhook-form";
import { useCreateWebhook, useWebhooks } from "@/lib/api/queries";
import type { WebhookWithSecret } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { canManageWebhooks } from "@/lib/permissions";

const PAGE_SIZE = 20;

export function WebhooksListPage() {
  const org = useCurrentOrg();
  const router = useRouter();
  const mayManage = canManageWebhooks(org.role);
  const [limit, setLimit] = useState(PAGE_SIZE);
  const [creating, setCreating] = useState(false);
  // The new webhook's secret, held only here until the person says they saved it.
  const [created, setCreated] = useState<WebhookWithSecret | null>(null);
  const webhooks = useWebhooks(org.id, { limit });
  const create = useCreateWebhook(org.id);

  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h2 className="text-lg font-semibold">Webhooks</h2>
          <p className="text-sm text-muted-foreground">
            A webhook gives a deployment a public address. Another system sends it signed events,
            and each one starts a run. Unsigned, stale or repeated events start nothing.
          </p>
        </div>
        {mayManage && !creating && !created && (
          <Button type="button" onClick={() => setCreating(true)}>
            New webhook
          </Button>
        )}
      </div>

      {created && (
        <SecretReveal
          title={`Signing secret for ${created.name}`}
          secret={created.secret}
          noun="secret"
          description={SIGNING_SECRET_DESCRIPTION}
          testId="webhook-secret"
          onDone={() => {
            const id = created.id;
            setCreated(null);
            router.push(`/orgs/${org.id}/webhooks/${id}`);
          }}
        />
      )}

      {creating && (
        <WebhookForm
          mode="create"
          orgId={org.id}
          pending={create.isPending}
          error={create.error}
          onClose={() => setCreating(false)}
          onSubmit={(input) =>
            create.mutate(input, {
              onSuccess: (webhook) => {
                setCreating(false);
                setCreated(webhook);
              },
            })
          }
        />
      )}

      <ErrorNotice error={webhooks.error} />
      {webhooks.isPending && !webhooks.error && <Spinner label="Loading webhooks" />}
      {webhooks.data && webhooks.data.items.length === 0 && (
        <Card>
          <CardHeader>
            <CardTitle>No webhooks yet</CardTitle>
            <CardDescription>
              {mayManage
                ? "Create one to run a deployment whenever another system has something new."
                : "Owners, admins and developers can create webhooks."}
            </CardDescription>
          </CardHeader>
        </Card>
      )}
      {webhooks.data && webhooks.data.items.length > 0 && (
        <Card>
          <CardContent className="p-0">
            <ul className="divide-y divide-border">
              {webhooks.data.items.map((webhook) => (
                <li key={webhook.id}>
                  <Link
                    href={`/orgs/${org.id}/webhooks/${webhook.id}`}
                    className="flex flex-wrap items-center justify-between gap-3 px-4 py-3 hover:bg-muted/40"
                  >
                    <div className="min-w-0 space-y-0.5">
                      <p className="text-sm font-medium">{webhook.name}</p>
                      <p className="text-xs text-muted-foreground">
                        Runs {webhook.deployment_name} · {webhook.accepted_total} accepted ·{" "}
                        {webhook.rejected_total} rejected
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {webhook.last_delivery_at
                          ? `Last delivery ${formatDateTime(webhook.last_delivery_at)}`
                          : "Nothing delivered yet"}
                      </p>
                    </div>
                    <Badge variant={webhook.enabled ? "success" : "muted"}>
                      {webhook.enabled ? "On" : "Off"}
                    </Badge>
                  </Link>
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      {webhooks.data && webhooks.data.total > webhooks.data.items.length && (
        <Button variant="outline" size="sm" onClick={() => setLimit((value) => value + PAGE_SIZE)}>
          Show more
        </Button>
      )}
    </div>
  );
}
