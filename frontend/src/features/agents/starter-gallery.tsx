import Link from "next/link";

import { Badge } from "@/components/ui/badge";
import { buttonVariants } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { STARTERS } from "@/features/agents/starters";

/** The first page of "Create an agent": five prepared ones, or a blank one. */
export function StarterGallery({ orgId }: { orgId: string }) {
  const href = (starter: string) => `/orgs/${orgId}/agents/new?starter=${starter}`;
  return (
    <div className="max-w-4xl space-y-6">
      <div className="flex flex-wrap items-start justify-between gap-4">
        <div className="space-y-1">
          <h2 className="text-lg font-semibold">Create an agent</h2>
          <p className="text-sm text-muted-foreground">
            Start from one of these and change whatever you like later.
          </p>
        </div>
        <Link href={href("blank")} className={buttonVariants({ variant: "outline" })}>
          Start from a blank agent
        </Link>
      </div>
      <ul className="grid gap-4 sm:grid-cols-2">
        {STARTERS.map((starter) => (
          <li key={starter.id} aria-label={starter.name}>
            <Card className="flex h-full flex-col">
              <CardHeader>
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <CardTitle>{starter.name}</CardTitle>
                  <Badge variant={starter.needs.length ? "muted" : "default"}>
                    {starter.needs.length ? `Needs ${starter.needs.join(" and ")}` : "Works now"}
                  </Badge>
                </div>
                <CardDescription>{starter.description}</CardDescription>
              </CardHeader>
              <CardContent className="flex flex-1 flex-col gap-4">
                <dl className="flex-1 space-y-3 text-sm">
                  <div>
                    <dt className="font-medium">On its own</dt>
                    <dd className="text-muted-foreground">{starter.alone.join(". ")}.</dd>
                  </div>
                  <div className="border-t border-dashed border-border pt-3">
                    <dt className="font-medium">Stops and asks you</dt>
                    <dd className="text-muted-foreground">{starter.asks}</dd>
                  </div>
                </dl>
                <Link
                  href={href(starter.id)}
                  aria-label={`Use this agent: ${starter.name}`}
                  className={buttonVariants({ variant: "outline" })}
                >
                  Use this agent
                </Link>
              </CardContent>
            </Card>
          </li>
        ))}
      </ul>
    </div>
  );
}
