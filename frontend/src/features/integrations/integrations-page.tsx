"use client";

import { useState } from "react";
import Link from "next/link";
import { useSearchParams } from "next/navigation";

import { ErrorNotice } from "@/components/error-notice";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Spinner } from "@/components/ui/spinner";
import { starterById } from "@/features/agents/starters";
import { IntegrationCard } from "@/features/integrations/integration-card";
import { IntegrationForm } from "@/features/integrations/integration-form";
import {
  isAiProvider,
  toConfig,
  type IntegrationFormValues,
} from "@/features/integrations/integration-form-model";
import { useCurrentOrg } from "@/features/orgs/org-context";
import { ApiError } from "@/lib/api-client";
import { useCreateIntegration, useIntegrations, useSaveSecret } from "@/lib/api/queries";
import { canManageIntegrations, canViewIntegrations } from "@/lib/permissions";

const PAGE_SIZE = 50;

export function IntegrationsPage() {
  const org = useCurrentOrg();
  if (!canViewIntegrations(org.role)) {
    return (
      <Card className="max-w-2xl">
        <CardContent className="p-6 text-sm text-muted-foreground">
          Only owners, admins and developers can see integrations.
        </CardContent>
      </Card>
    );
  }
  return <IntegrationsList orgId={org.id} mayManage={canManageIntegrations(org.role)} />;
}

type Kind = "ai" | "service";

const SECTIONS: Record<Kind, { title: string; about: string; add: string; empty: string }> = {
  ai: {
    title: "AI providers",
    about:
      "The AI service your agents think with, on your own account. Different agents can use different ones.",
    add: "Connect an AI provider",
    empty: "No AI provider is connected yet.",
  },
  service: {
    title: "Other services",
    about: "Outside services that agents can use through their tools.",
    add: "Add integration",
    empty: "No integrations yet.",
  },
};

/** For people sent here in the middle of something: the way back to it. */
function WayBack({ orgId }: { orgId: string }) {
  const params = useSearchParams();
  const starter = starterById(params.get("starter"));
  if (!starter && params.get("setup") === null) return null;
  return (
    <Link
      href={starter ? `/orgs/${orgId}/agents/new?starter=${starter.id}` : `/orgs/${orgId}`}
      className="text-sm text-accent hover:underline"
    >
      {starter ? `Back to ${starter.name}` : "Back to setting up your first agent"}
    </Link>
  );
}

function IntegrationsList({ orgId, mayManage }: { orgId: string; mayManage: boolean }) {
  const [limit, setLimit] = useState(PAGE_SIZE);
  const [adding, setAdding] = useState<Kind | null>(null);
  const integrations = useIntegrations(orgId, limit);
  const create = useCreateIntegration(orgId);
  const saveSecret = useSaveSecret(orgId);
  const items = integrations.data?.items;

  function add(values: IntegrationFormValues) {
    const secret = values.secret.trim();
    saveSecret.reset();
    create.mutate(
      {
        provider: values.provider,
        name: values.name,
        config: toConfig(values),
        ...(secret ? { secret } : {}),
      },
      { onSuccess: () => setAdding(null) },
    );
  }

  const nameTaken =
    create.error instanceof ApiError && create.error.code === "integration_name_taken";
  // A connection that was left without its key can simply be given this one. A service by address is
  // left out, because the address that was typed may not be the one that is saved.
  const unfinished = nameTaken
    ? items?.find(
        (item) =>
          item.provider === create.variables?.provider &&
          item.name === create.variables.name &&
          isAiProvider(item.provider) &&
          item.provider !== "custom_ai" &&
          !item.has_credential,
      )
    : undefined;

  return (
    <div className="max-w-3xl space-y-6">
      <div className="space-y-1">
        <h2 className="text-lg font-semibold">Integrations</h2>
        <p className="text-sm text-muted-foreground">
          Connections to outside services. Keys and secrets are stored encrypted and can be replaced
          or removed, but never shown again.
        </p>
        <WayBack orgId={orgId} />
      </div>

      {!mayManage && (
        <Alert variant="info">
          Only owners and admins can add or change integrations and their secrets.
        </Alert>
      )}
      <ErrorNotice error={integrations.error} />
      {integrations.isPending && !integrations.error && <Spinner label="Loading integrations" />}

      {(["ai", "service"] as const).map((kind) => {
        const section = SECTIONS[kind];
        const shown = items?.filter((item) => isAiProvider(item.provider) === (kind === "ai"));
        return (
          <section key={kind} aria-label={section.title} className="space-y-3">
            <div className="flex flex-wrap items-start justify-between gap-3">
              <div className="space-y-1">
                <h3 className="font-semibold">{section.title}</h3>
                <p className="text-sm text-muted-foreground">{section.about}</p>
              </div>
              {mayManage && adding === null && (
                <Button
                  variant={kind === "ai" ? "default" : "outline"}
                  onClick={() => {
                    create.reset();
                    saveSecret.reset();
                    setAdding(kind);
                  }}
                >
                  {section.add}
                </Button>
              )}
            </div>

            {adding === kind && (
              <Card>
                <CardContent className="p-5">
                  <IntegrationForm
                    mode="create"
                    kind={kind}
                    pending={create.isPending || saveSecret.isPending}
                    error={saveSecret.error ?? create.error}
                    unfinished={unfinished}
                    onFinish={(integrationId, secret) =>
                      saveSecret.mutate(
                        { integrationId, secret },
                        { onSuccess: () => setAdding(null) },
                      )
                    }
                    onCancel={() => setAdding(null)}
                    onSubmit={add}
                  />
                </CardContent>
              </Card>
            )}

            {shown?.length === 0 && adding !== kind && (
              <Card>
                <CardContent className="p-6 text-sm text-muted-foreground">
                  {section.empty}{" "}
                  {!mayManage
                    ? "An owner or admin can add one."
                    : kind === "ai"
                      ? "Connect one to run agents on your own account."
                      : "Add one to let agents use an outside service."}
                </CardContent>
              </Card>
            )}

            {shown && shown.length > 0 && (
              <ul className="space-y-3">
                {shown.map((integration) => (
                  <li key={integration.id}>
                    <IntegrationCard
                      orgId={orgId}
                      integration={integration}
                      mayManage={mayManage}
                    />
                  </li>
                ))}
              </ul>
            )}
          </section>
        );
      })}

      {integrations.data && integrations.data.total > integrations.data.items.length && (
        <Button variant="outline" size="sm" onClick={() => setLimit((value) => value + PAGE_SIZE)}>
          Show more
        </Button>
      )}
    </div>
  );
}
