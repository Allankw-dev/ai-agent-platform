"use client";

import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConnectAiBanner } from "@/features/orgs/connect-ai-banner";
import { useSetupStatus } from "@/lib/api/queries";
import type { OrgRole } from "@/lib/api/types";
import { canManageAgents, canManageIntegrations, canRunAgents } from "@/lib/permissions";
import { cn } from "@/lib/utils";

const BUILDERS = "An owner, admin or developer can do this.";

/**
 * The way to a first answer, on the Overview. Progress comes from what exists, so it cannot be wrong,
 * and the guide is gone once an agent has answered. Shows nothing while loading or if that fails.
 */
export function SetupGuide({ orgId, role }: { orgId: string; role: OrgRole }) {
  const setup = useSetupStatus(orgId);
  if (!setup.data) return null;
  if (setup.data.answered) return <ConnectAiBanner orgId={orgId} role={role} />;

  const steps = [
    {
      title: "Connect an AI account",
      about:
        "Agents think with your own account, so you choose the company and you see its bill. The key is stored encrypted and never shown again.",
      done: setup.data.ai_ready,
      action: "Connect an AI account",
      href: `/orgs/${orgId}/integrations?setup=1`,
      allowed: canManageIntegrations(role),
      who: "An owner or admin can do this.",
    },
    {
      title: "Pick a starter agent",
      about: "Five prepared agents. Two of them need nothing else.",
      done: setup.data.agent_id !== null,
      action: "See the starter agents",
      href: `/orgs/${orgId}/agents/new`,
      allowed: canManageAgents(role),
      who: BUILDERS,
    },
    {
      title: "Try it",
      about: "Give it one real task and read the answer. This guide then disappears.",
      done: false,
      action: "Try your agent",
      href: `/orgs/${orgId}/agents/${setup.data.agent_id}`,
      allowed: canRunAgents(role),
      who: BUILDERS,
    },
  ];
  const next = steps.findIndex((step) => !step.done);

  return (
    <Card>
      <CardHeader>
        <CardTitle>Get your first agent working</CardTitle>
        <CardDescription>
          Three steps, about five minutes. Agents ask before they change anything outside Ackgate.
        </CardDescription>
      </CardHeader>
      <CardContent>
        <ol className="space-y-5">
          {steps.map((step, index) => (
            <li
              key={step.title}
              aria-current={index === next ? "step" : undefined}
              className="flex gap-4"
            >
              <span
                aria-hidden
                className={cn(
                  "flex size-7 shrink-0 items-center justify-center rounded-full border text-sm",
                  index === next
                    ? "border-accent text-foreground"
                    : "border-border text-muted-foreground",
                )}
              >
                {index + 1}
              </span>
              <div className="min-w-0 space-y-2">
                <div className="flex flex-wrap items-center gap-2">
                  <h3 className="font-medium">{step.title}</h3>
                  {step.done && <Badge variant="default">Done</Badge>}
                </div>
                {index === next && (
                  <>
                    <p className="text-sm text-muted-foreground">{step.about}</p>
                    {step.allowed ? (
                      <Link href={step.href} className={buttonVariants()}>
                        {step.action}
                      </Link>
                    ) : (
                      <p className="text-sm">{step.who}</p>
                    )}
                  </>
                )}
              </div>
            </li>
          ))}
        </ol>
      </CardContent>
    </Card>
  );
}
