"use client";

import { useState } from "react";

import { ErrorNotice } from "@/components/error-notice";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { ApiKeyStatusBadge } from "@/features/api-keys/api-key-status-badge";
import { CreateApiKeyForm } from "@/features/api-keys/create-api-key-form";
import { SecretReveal } from "@/features/api-keys/secret-reveal";
import { useCurrentOrg } from "@/features/orgs/org-context";
import { useApiKeys, useRevokeApiKey, useRotateApiKey } from "@/lib/api/queries";
import type { ApiKey, ApiKeyCreated } from "@/lib/api/types";
import { formatDateTime } from "@/lib/format";
import { canManageApiKeys } from "@/lib/permissions";

const PAGE_SIZE = 20;
const DANGER = "border-danger/40 text-danger hover:bg-danger/10";

const EXAMPLE = `curl -X POST "<your API address>/api/v1/deployments/<deployment slug>/runs" \\
  -H "Authorization: Bearer $API_KEY" \\
  -H "Idempotency-Key: $(uuidgen)" \\
  -H "Content-Type: application/json" \\
  -d '{"message": "Hello"}'`;

type Pending = { id: string; action: "rotate" | "revoke" } | null;

function reach(key: ApiKey) {
  if (key.deployment_ids === null) return "Every deployment";
  const n = key.deployment_ids.length;
  return `${n} ${n === 1 ? "deployment" : "deployments"}`;
}

export function ApiKeysPage() {
  const org = useCurrentOrg();
  const allowed = canManageApiKeys(org.role);
  const [limit, setLimit] = useState(PAGE_SIZE);
  const keys = useApiKeys(org.id, limit, allowed);
  const rotate = useRotateApiKey(org.id);
  const revoke = useRevokeApiKey(org.id);
  const [creating, setCreating] = useState(false);
  const [reveal, setReveal] = useState<{ title: string; key: ApiKeyCreated } | null>(null);
  const [pending, setPending] = useState<Pending>(null);

  if (!allowed) {
    return (
      <Card className="max-w-2xl">
        <CardContent className="p-6 text-sm text-muted-foreground">
          Only owners and admins can manage API keys.
        </CardContent>
      </Card>
    );
  }

  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-3">
        <div className="space-y-1">
          <h2 className="page-title">API keys</h2>
          <p className="text-sm text-muted-foreground">
            A key lets a program start and follow runs of your deployments. Keys act for the whole
            organization, so keep them secret and give each program its own.
          </p>
        </div>
        {!creating && !reveal && (
          <Button type="button" onClick={() => setCreating(true)}>
            Create key
          </Button>
        )}
      </div>

      {reveal && (
        <SecretReveal
          title={reveal.title}
          secret={reveal.key.secret}
          onDone={() => setReveal(null)}
        />
      )}
      {creating && (
        <CreateApiKeyForm
          orgId={org.id}
          onClose={() => setCreating(false)}
          onCreated={(key) => {
            setCreating(false);
            setReveal({ title: `Your new key “${key.name}”`, key });
          }}
        />
      )}

      <ErrorNotice error={keys.error} />
      {keys.isPending && !keys.error && <Spinner label="Loading API keys" />}
      {keys.data && keys.data.items.length === 0 && (
        <Card>
          <CardHeader>
            <CardTitle>No API keys yet</CardTitle>
            <CardDescription>Create a key to call a deployment from your own code.</CardDescription>
          </CardHeader>
        </Card>
      )}
      {keys.data && keys.data.items.length > 0 && (
        <Card>
          <CardContent className="p-0">
            <ErrorNotice error={rotate.error ?? revoke.error} />
            <ul className="divide-y divide-border">
              {keys.data.items.map((key) => (
                <li key={key.id} className="space-y-2 px-4 py-3">
                  <div className="flex flex-wrap items-center justify-between gap-3">
                    <div className="min-w-0 space-y-0.5">
                      <p className="text-sm font-medium">
                        {key.name} <ApiKeyStatusBadge status={key.status} />
                      </p>
                      <p className="text-xs text-muted-foreground">
                        <span className="font-mono">{key.prefix}…</span> · {key.scopes.join(", ")} ·{" "}
                        {reach(key)}
                      </p>
                      <p className="text-xs text-muted-foreground">
                        {key.last_used_at
                          ? `Last used ${formatDateTime(key.last_used_at)}`
                          : "Never used"}
                        {key.expires_at ? ` · Expires ${formatDateTime(key.expires_at)}` : ""}
                        {key.rate_limit_per_minute
                          ? ` · ${key.rate_limit_per_minute} requests/min`
                          : ""}
                      </p>
                    </div>
                    {key.status === "active" && pending?.id !== key.id && (
                      <div className="flex gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => setPending({ id: key.id, action: "rotate" })}
                        >
                          Rotate
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className={DANGER}
                          onClick={() => setPending({ id: key.id, action: "revoke" })}
                        >
                          Revoke
                        </Button>
                      </div>
                    )}
                  </div>
                  {pending?.id === key.id && pending.action === "rotate" && (
                    <div className="space-y-2">
                      <p className="text-sm">
                        Make a new key with the same settings? The old key keeps working until you
                        revoke it, so you can switch your program over first.
                      </p>
                      <div className="flex gap-2">
                        <Button
                          type="button"
                          size="sm"
                          disabled={rotate.isPending}
                          onClick={() =>
                            rotate.mutate(key.id, {
                              onSuccess: (created) => {
                                setPending(null);
                                setReveal({ title: `Replacement for “${key.name}”`, key: created });
                              },
                            })
                          }
                        >
                          {rotate.isPending ? "Rotating…" : "Yes, rotate"}
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          onClick={() => setPending(null)}
                        >
                          Cancel
                        </Button>
                      </div>
                    </div>
                  )}
                  {pending?.id === key.id && pending.action === "revoke" && (
                    <div className="space-y-2">
                      <p className="text-sm">
                        Revoke “{key.name}”? Programs using it stop working immediately, and this
                        cannot be undone.
                      </p>
                      <div className="flex gap-2">
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          className={DANGER}
                          disabled={revoke.isPending}
                          onClick={() =>
                            revoke.mutate(key.id, { onSuccess: () => setPending(null) })
                          }
                        >
                          {revoke.isPending ? "Revoking…" : "Yes, revoke"}
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="ghost"
                          onClick={() => setPending(null)}
                        >
                          Cancel
                        </Button>
                      </div>
                    </div>
                  )}
                </li>
              ))}
            </ul>
          </CardContent>
        </Card>
      )}
      {keys.data && keys.data.total > keys.data.items.length && (
        <Button variant="outline" size="sm" onClick={() => setLimit((value) => value + PAGE_SIZE)}>
          Show more
        </Button>
      )}

      <Card>
        <CardHeader>
          <CardTitle>Using a key</CardTitle>
          <CardDescription>
            Send it as a bearer token. The answer is <code>202</code> with links to follow the run.
            Add an <code>Idempotency-Key</code> so a retry cannot start a second run.
          </CardDescription>
        </CardHeader>
        <CardContent>
          <pre
            tabIndex={0}
            role="region"
            aria-label="Example: starting a run with a key"
            className="overflow-x-auto rounded-md border border-border bg-muted p-3 font-mono text-xs"
          >
            {EXAMPLE}
          </pre>
        </CardContent>
      </Card>
    </div>
  );
}
